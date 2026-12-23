from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from docxtpl import DocxTemplate


def normaliser_valeur(valeur: Any, valeur_vide: str = "") -> str:
    """Convertit une valeur JSON en texte propre ; renvoie `valeur_vide` si absente ou vide."""
    if valeur is None:
        return valeur_vide
    if isinstance(valeur, list):
        elements = [str(v).strip() for v in valeur if v is not None and str(v).strip()]
        return ", ".join(elements) if elements else valeur_vide
    texte = str(valeur).strip()
    return texte if texte else valeur_vide


def generate_compliance_docx_bytes(
    data: dict[str, Any],
    modele_docx: str | Path,
    valeur_vide: str = "",
) -> tuple[bytes, dict[str, list[str]]]:
    """
    Remplit un modèle Word (.docx) en mémoire à partir du dictionnaire JSON validé.
    Renvoie un tuple : (octets_du_docx, rapport_des_champs).
    """
    modele_path = Path(modele_docx)
    if not modele_path.is_file():
        raise FileNotFoundError(
            f"Modèle Word introuvable : '{modele_path}'. "
            "Vérifiez que le fichier .docx est bien présent."
        )

    # 1. Normaliser les clés (accepte aussi bien "SIREN" que "{{SIREN}}")
    # Si un sous-objet (dict) est présent au 1er niveau, on expose aussi ses clés à plat
    donnees: dict[str, Any] = {}
    for cle, val in data.items():
        cle_propre = cle.strip("{} ")
        donnees[cle_propre] = val
        if isinstance(val, dict):
            for sous_cle, sous_val in val.items():
                sous_cle_propre = sous_cle.strip("{} ")
                donnees.setdefault(sous_cle_propre, sous_val)

    # 2. Charger le modèle Word et récupérer dynamiquement ses variables Jinja2
    tpl = DocxTemplate(str(modele_path))
    champs_du_word = sorted(tpl.get_undeclared_template_variables())

    # 3. Construire le contexte complet pour chaque champ du Word
    contexte: dict[str, Any] = {}
    champs_remplis: list[str] = []
    champs_vides: list[str] = []

    for champ in champs_du_word:
        valeur_brute = donnees.get(champ)
        # Si le template utilise une notation pointée (ex: {{ entite.siren }}), on garde le dict
        if isinstance(valeur_brute, dict):
            contexte[champ] = {
                k: normaliser_valeur(v, valeur_vide=valeur_vide)
                for k, v in valeur_brute.items()
            }
            champs_remplis.append(champ)
        else:
            valeur = normaliser_valeur(valeur_brute, valeur_vide=valeur_vide)
            contexte[champ] = valeur
            if valeur.strip():
                champs_remplis.append(champ)
            else:
                champs_vides.append(champ)

    # 4. Rendu XML sécurisé en mémoire (BytesIO)
    tpl.render(contexte, autoescape=True)
    buffer = io.BytesIO()
    tpl.save(buffer)

    champs_json_ignores = sorted(set(donnees.keys()) - set(champs_du_word))
    rapport = {
        "remplis": champs_remplis,
        "vides": champs_vides,
        "ignores": champs_json_ignores,
    }
    return buffer.getvalue(), rapport


def remplir_document_word(
    modele_docx: str | Path,
    fichier_json: str | Path,
    sortie_docx: str | Path,
    valeur_vide: str = "",
) -> dict[str, list[str]]:
    """Version fichier-vers-fichier (compatible ligne de commande)."""
    with open(fichier_json, "r", encoding="utf-8") as f:
        donnees_brutes: dict[str, Any] = json.load(f)

    docx_bytes, rapport = generate_compliance_docx_bytes(
        data=donnees_brutes,
        modele_docx=modele_docx,
        valeur_vide=valeur_vide,
    )
    Path(sortie_docx).write_bytes(docx_bytes)
    return rapport