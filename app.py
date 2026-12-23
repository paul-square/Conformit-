"""Application Streamlit — Conformité (UI fidèle au design original, backend Docling 100 % local)."""

from __future__ import annotations

import html
import uuid
from datetime import datetime
from typing import Any

import streamlit as st

from backend import DepositedFile, extract_dossier_local
from utils.compliance import (
    extract_verdict_entry,
    format_file_size,
    format_french_date,
    format_json_pretty,
    normalize_compliance_sections,
    validate_and_parse_json,
)
from utils.pdf_generator import generate_compliance_pdf_bytes
from pathlib import Path
from utils.docx_generator import generate_compliance_docx_bytes

DOCX_TEMPLATE_PATH = Path("templates/03_Modele_Avis_Conformite_BPCE.docx")

st.set_page_config(
    page_title="Conformité",
    layout="centered",
    initial_sidebar_state="collapsed",
)

JSON_PLACEHOLDER = """{
  "reference": "CONF-2026-042",
  "statut": "Conforme",
  "entite": {
    "raison_sociale": "Atelier Exemple",
    "siren": "123 456 789"
  },
  "synthese": "L'ensemble des justificatifs administratifs transmis est complet et valide.",
  "pieces_controlees": [
    "Extrait Kbis",
    "Attestation URSSAF"
  ]
}"""


def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

        /* Masquage complet de l'habillage Streamlit et du conteneur <style> invisible */
        #MainMenu,
        footer,
        header[data-testid="stHeader"],
        [data-testid="stToolbar"],
        [data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"],
        .stAppDeployButton,
        [data-testid="stElementContainer"]:has(style) {
            display: none !important;
        }

        ::selection {
            background-color: #ede9fe;
            color: #3b0764;
        }

        html, body, [class*="css"] {
            font-family: 'Plus Jakarta Sans', ui-sans-serif, system-ui, -apple-system, sans-serif !important;
            color: #18181b;
            -webkit-font-smoothing: antialiased;
            -moz-osx-font-smoothing: grayscale;
        }

        .stApp,
        [data-testid="stAppViewContainer"] {
            background-color: #f2f2f5 !important;
        }

        /* =====================================================================
           Centrage vertical et horizontal sur l'écran
           ===================================================================== */
        [data-testid="stMain"],
        section.main {
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            min-height: 100dvh !important;
            width: 100% !important;
        }

        [data-testid="stMainBlockContainer"],
        .block-container {
            max-width: 672px !important;
            width: 100% !important;
            min-height: 100dvh !important;
            box-sizing: border-box !important;
            display: flex !important;
            flex-direction: column !important;
            justify-content: center !important;
            padding: 2.75rem 1.25rem !important;
            margin: 0 auto !important;
        }

        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"],
        .block-container > [data-testid="stVerticalBlock"] {
            flex: 0 0 auto !important;
            height: auto !important;
            max-height: none !important;
            overflow: visible !important;
            width: 100% !important;
            margin-top: auto !important;
            margin-bottom: auto !important;
        }

        @keyframes fadeUpEnter {
            0% { opacity: 0; transform: translateY(8px); }
            100% { opacity: 1; transform: translateY(0); }
        }

        @keyframes subtleScaleIn {
            0% { opacity: 0; transform: scale(0.988) translateY(6px); }
            100% { opacity: 1; transform: scale(1) translateY(0); }
        }

        .minimal-scroll::-webkit-scrollbar {
            width: 6px;
            height: 6px;
        }
        .minimal-scroll::-webkit-scrollbar-track {
            background: transparent;
        }
        .minimal-scroll::-webkit-scrollbar-thumb {
            background-color: #d4d4d8;
            border-radius: 999px;
        }
        .minimal-scroll::-webkit-scrollbar-thumb:hover {
            background-color: #a1a1aa;
        }

        /* =====================================================================
           Champ « Numéro de dossier » harmonisé
           ===================================================================== */
        .st-key-dossier_bar {
            margin-bottom: 0.75rem !important;
            width: 100% !important;
        }

        .st-key-dossier_bar [data-testid="InputInstructions"] {
            display: none !important;
        }

        .st-key-dossier_bar [data-baseweb="input"] {
            border-radius: 12px !important;
            border: 1px solid #e4e4e7 !important;
            background-color: #ffffff !important;
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02) !important;
            transition: border-color 150ms ease, box-shadow 150ms ease !important;
        }

        .st-key-dossier_bar [data-baseweb="input"]:focus-within {
            border-color: #4c1d95 !important;
            box-shadow: 0 0 0 3px rgba(76, 29, 149, 0.08) !important;
        }

        .st-key-dossier_bar [data-baseweb="base-input"] {
            background-color: transparent !important;
        }

        .st-key-dossier_bar input {
            font-family: 'Plus Jakarta Sans', ui-sans-serif, system-ui, sans-serif !important;
            font-size: 0.875rem !important;
            color: #18181b !important;
            padding: 0.6rem 1rem !important;
        }

        .st-key-dossier_bar input::placeholder {
            color: #a1a1aa !important;
            opacity: 1 !important;
        }

        /* Spinner d'extraction centré */
        [data-testid="stSpinner"] {
            display: flex !important;
            justify-content: center !important;
            color: #4c1d95 !important;
            font-size: 0.875rem !important;
            margin-top: 0.5rem !important;
        }

        /* =====================================================================
           ÉTAPE 1 : Carte blanche unique en pointillés
           ===================================================================== */
        .st-key-dropcard_empty,
        .st-key-dropcard_filled {
            background-color: #ffffff !important;
            border: 1.5px dashed #d4d4d8 !important;
            border-radius: 16px !important;
            box-shadow: 0 1px 3px rgba(24, 24, 27, 0.04), 0 12px 32px rgba(24, 24, 27, 0.05) !important;
            width: 100% !important;
            box-sizing: border-box !important;
            height: auto !important;
            max-height: none !important;
            overflow: visible !important;
            transition: border-color 200ms ease, box-shadow 200ms ease !important;
            animation: subtleScaleIn 340ms cubic-bezier(0.16, 1, 0.3, 1) both;
        }

        .st-key-dropcard_empty {
            padding: 3.75rem 2.5rem !important;
        }

        .st-key-dropcard_filled {
            padding: 2rem 2rem 1.4rem 2rem !important;
        }

        .st-key-dropcard_empty:hover,
        .st-key-dropcard_filled:hover {
            border-color: #a1a1aa !important;
        }

        .st-key-dropcard_empty > div,
        .st-key-dropcard_filled > div,
        [data-testid="stElementContainer"]:has([data-testid="stFileUploader"]) {
            width: 100% !important;
        }

        /* Zone Drag & Drop native transformée en bloc héro 100 % centré */
        [data-testid="stFileUploader"] {
            background: transparent !important;
            border: none !important;
            padding: 0 !important;
            margin: 0 !important;
            box-shadow: none !important;
            width: 100% !important;
        }

        [data-testid="stFileUploader"] label[data-testid="stWidgetLabel"],
        [data-testid="stFileUploaderFile"],
        [data-testid="stFileUploader"] ul {
            display: none !important;
        }

        [data-testid="stFileUploaderDropzone"] {
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            justify-content: center !important;
            text-align: center !important;
            gap: 0 !important;
            width: 100% !important;
            background-color: transparent !important;
            border: none !important;
            border-radius: 12px !important;
            padding: 0.25rem 0.5rem !important;
            margin: 0 !important;
            box-shadow: none !important;
        }

        [data-testid="stFileUploaderDropzone"] > * {
            margin-left: auto !important;
            margin-right: auto !important;
        }

        /* Badge icône Upload centré */
        [data-testid="stFileUploaderDropzone"]::before {
            content: "" !important;
            display: block !important;
            width: 48px !important;
            height: 48px !important;
            min-height: 48px !important;
            border-radius: 12px !important;
            background-color: #f4f4f5 !important;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%2371717a' stroke-width='1.75' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4'/%3E%3Cpolyline points='17 8 12 3 7 8'/%3E%3Cline x1='12' x2='12' y1='3' y2='15'/%3E%3C/svg%3E") !important;
            background-repeat: no-repeat !important;
            background-position: center !important;
            background-size: 20px 20px !important;
            margin: 0 auto 1.15rem auto !important;
            transition: background-color 200ms ease !important;
        }

        [data-testid="stFileUploaderDropzone"]:hover::before {
            background-color: #ede9fe !important;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%234c1d95' stroke-width='1.75' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4'/%3E%3Cpolyline points='17 8 12 3 7 8'/%3E%3Cline x1='12' x2='12' y1='3' y2='15'/%3E%3C/svg%3E") !important;
        }

        /* Titre et sous-titre centrés dans la zone de dépôt */
        [data-testid="stFileUploaderDropzoneInstructions"] {
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            justify-content: center !important;
            text-align: center !important;
            margin: 0 auto !important;
            padding: 0 !important;
            width: 100% !important;
            max-width: 27rem !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"] > * {
            display: none !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"]::before {
            content: "Déposez un dossier" !important;
            display: block !important;
            font-family: 'Plus Jakarta Sans', ui-sans-serif, system-ui, sans-serif !important;
            font-size: 1.375rem !important;
            font-weight: 600 !important;
            letter-spacing: -0.02em !important;
            line-height: 1.3 !important;
            color: #18181b !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"]::after {
            content: "Glissez tous les justificatifs et documents administratifs ici, ou sélectionnez vos fichiers." !important;
            display: block !important;
            font-family: 'Plus Jakarta Sans', ui-sans-serif, system-ui, sans-serif !important;
            font-size: 0.875rem !important;
            font-weight: 400 !important;
            line-height: 1.6 !important;
            color: #71717a !important;
            margin-top: 0.5rem !important;
            margin-bottom: 1.15rem !important;
        }

        /* Bouton « Sélectionner des fichiers » parfaitement centré */
        [data-testid="stFileUploaderDropzone"] > span,
        [data-testid="stFileUploaderDropzone"] > div:not([data-testid="stFileUploaderDropzoneInstructions"]) {
            display: flex !important;
            justify-content: center !important;
            align-items: center !important;
            margin: 0 auto !important;
            width: auto !important;
        }

        [data-testid="stFileUploaderDropzone"] button {
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
            margin: 0 auto !important;
            font-size: 0 !important;
            line-height: 0 !important;
            color: transparent !important;
            background-color: #f5f3ff !important;
            border: 1px solid #ddd6fe !important;
            border-radius: 10px !important;
            padding: 0.5rem 1.15rem !important;
            min-height: 38px !important;
            width: auto !important;
            box-shadow: 0 1px 2px rgba(76, 29, 149, 0.05) !important;
            transition: background-color 150ms ease, border-color 150ms ease !important;
        }

        [data-testid="stFileUploaderDropzone"] button * {
            display: none !important;
        }

        [data-testid="stFileUploaderDropzone"] button::after {
            content: "Sélectionner des fichiers" !important;
            font-family: 'Plus Jakarta Sans', ui-sans-serif, system-ui, sans-serif !important;
            font-size: 0.84rem !important;
            font-weight: 500 !important;
            line-height: 1.2 !important;
            color: #4c1d95 !important;
            white-space: nowrap !important;
        }

        [data-testid="stFileUploaderDropzone"] button:hover {
            background-color: #ede9fe !important;
            border-color: #c4b5fd !important;
        }

        /* =====================================================================
           Liste des fichiers déposés
           ===================================================================== */
        .deposited-divider {
            border-top: 1px solid rgba(228, 228, 231, 0.85);
            margin-top: 0.75rem;
            padding-top: 1rem;
            margin-bottom: 0.25rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 0.75rem;
            color: #71717a;
            font-variant-numeric: tabular-nums;
        }

        .st-key-filelist,
        .st-key-filelist [data-testid="stVerticalBlock"] {
            gap: 0 !important;
            width: 100% !important;
            height: auto !important;
            max-height: none !important;
            overflow: visible !important;
        }

        .st-key-filelist [data-testid="stHorizontalBlock"] {
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 0.5rem !important;
            padding: 0.35rem 0 !important;
            border-bottom: 1px solid #f4f4f5 !important;
        }

        .st-key-filelist > div:last-child [data-testid="stHorizontalBlock"],
        .st-key-filelist [data-testid="stVerticalBlock"] > div:last-child [data-testid="stHorizontalBlock"] {
            border-bottom: none !important;
        }

        .st-key-filelist [data-testid="stMarkdownContainer"] p {
            margin: 0 !important;
        }

        .deposited-row-info {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.85rem;
            font-size: 0.875rem;
            line-height: 1.45;
            padding: 0.15rem 0;
        }

        .deposited-row-name {
            color: #27272a;
            font-weight: 400;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

        .deposited-row-size {
            color: #a1a1aa;
            font-size: 0.75rem;
            font-variant-numeric: tabular-nums;
            flex-shrink: 0;
        }

        .st-key-filelist [data-testid="stColumn"]:last-child,
        .st-key-filelist [data-testid="stButton"] {
            display: flex !important;
            justify-content: flex-end !important;
            align-items: center !important;
            width: auto !important;
        }

        .st-key-filelist [data-testid="stButton"] > button {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            color: #a1a1aa !important;
            width: 28px !important;
            height: 28px !important;
            min-width: 28px !important;
            min-height: 28px !important;
            padding: 0 !important;
            border-radius: 6px !important;
            font-size: 0.82rem !important;
            line-height: 1 !important;
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
        }

        .st-key-filelist [data-testid="stButton"] > button:hover {
            background-color: #f4f4f5 !important;
            color: #18181b !important;
        }

        /* =====================================================================
           Boutons d'action primaires (#4c1d95) et secondaires
           ===================================================================== */
        [data-testid="stButton"] > button[kind="primary"],
        [data-testid="stButton"] > button[data-testid="stBaseButton-primary"],
        [data-testid="stDownloadButton"] > button[kind="primary"],
        [data-testid="stDownloadButton"] > button[data-testid="stBaseButton-primary"] {
            background-color: #4c1d95 !important;
            color: #ffffff !important;
            border: none !important;
            border-radius: 12px !important;
            min-height: 44px !important;
            padding: 0.6rem 1.75rem !important;
            font-size: 0.875rem !important;
            font-weight: 500 !important;
            letter-spacing: -0.005em !important;
            white-space: nowrap !important;
            width: auto !important;
            box-shadow: 0 1px 2px rgba(76, 29, 149, 0.25), 0 6px 16px rgba(76, 29, 149, 0.16) !important;
            transition: background-color 150ms ease, transform 120ms ease, box-shadow 150ms ease !important;
        }

        [data-testid="stButton"] > button[kind="primary"]:hover,
        [data-testid="stButton"] > button[data-testid="stBaseButton-primary"]:hover,
        [data-testid="stDownloadButton"] > button[kind="primary"]:hover,
        [data-testid="stDownloadButton"] > button[data-testid="stBaseButton-primary"]:hover {
            background-color: #3b0764 !important;
            color: #ffffff !important;
        }

        [data-testid="stButton"] > button[kind="primary"]:active,
        [data-testid="stButton"] > button[data-testid="stBaseButton-primary"]:active,
        [data-testid="stDownloadButton"] > button[kind="primary"]:active,
        [data-testid="stDownloadButton"] > button[data-testid="stBaseButton-primary"]:active {
            transform: translateY(0.5px) !important;
        }

        .st-key-btn_extract,
        .st-key-btn_continue,
        .st-key-btn_submit,
        .st-key-btn_download_docx,
        .st-key-btn_reset {
            display: flex !important;
            justify-content: center !important;
            width: 100% !important;
            margin-left: auto !important;
            margin-right: auto !important;
        }

        .st-key-btn_extract,
        .st-key-btn_continue,
        .st-key-btn_submit {
            margin-top: 0.5rem !important;
        }

        .st-key-btn_extract [data-testid="stButton"],
        .st-key-btn_continue [data-testid="stButton"],
        .st-key-btn_submit [data-testid="stButton"],
        .st-key-btn_download_docx [data-testid="stDownloadButton"],
        .st-key-btn_reset [data-testid="stButton"] {
            display: flex !important;
            justify-content: center !important;
            width: auto !important;
            margin-left: auto !important;
            margin-right: auto !important;
        }

        [data-testid="stButton"] > button[kind="secondary"],
        [data-testid="stButton"] > button[data-testid="stBaseButton-secondary"] {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            color: #71717a !important;
            font-size: 0.875rem !important;
            font-weight: 400 !important;
            padding: 0.25rem 0.55rem !important;
            min-height: 32px !important;
            border-radius: 8px !important;
            white-space: nowrap !important;
            transition: color 150ms ease, background-color 150ms ease !important;
        }

        [data-testid="stButton"] > button[kind="secondary"]:hover,
        [data-testid="stButton"] > button[data-testid="stBaseButton-secondary"]:hover {
            color: #18181b !important;
            background-color: rgba(24, 24, 27, 0.04) !important;
        }

        /* =====================================================================
           Cadre « Texte extrait »
           ===================================================================== */
        .extracted-card {
            margin-top: 1.25rem;
            margin-bottom: 0.35rem;
            border-radius: 16px;
            border: 1px solid #e4e4e7;
            background-color: #ffffff;
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02), 0 10px 30px rgba(24, 24, 27, 0.03);
            overflow: hidden;
            animation: fadeUpEnter 320ms cubic-bezier(0.16, 1, 0.3, 1) both;
        }

        .extracted-card-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            border-bottom: 1px solid #f4f4f5;
            padding: 0.875rem 1.5rem;
        }

        .extracted-card-title {
            font-size: 0.875rem;
            font-weight: 500;
            color: #18181b;
            margin: 0;
        }

        .extracted-card-meta {
            font-size: 0.75rem;
            color: #71717a;
            font-variant-numeric: tabular-nums;
        }

        .extracted-card-meta-warn {
            color: #be123c;
            font-weight: 500;
        }

        .extracted-card-body {
            padding: 1.25rem 1.5rem;
            font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 13px;
            line-height: 1.65;
            color: #27272a;
            white-space: pre-wrap;
            word-break: break-word;
            min-height: 180px;
            max-height: 360px;
            overflow-y: auto;
        }

        /* =====================================================================
           ÉTAPE 2 : Éditeur JSON
           ===================================================================== */
        .json-step-title {
            font-size: 1.5rem;
            font-weight: 600;
            letter-spacing: -0.025em;
            color: #18181b;
            margin: 0.25rem 0 0.5rem 0;
        }

        .stTextArea > div {
            border-radius: 16px !important;
            border: 1px solid #e4e4e7 !important;
            background-color: #ffffff !important;
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02), 0 10px 30px rgba(24, 24, 27, 0.03) !important;
            transition: border-color 150ms ease, box-shadow 150ms ease !important;
        }

        .stTextArea > div:focus-within {
            border-color: #4c1d95 !important;
            box-shadow: 0 0 0 3px rgba(76, 29, 149, 0.08) !important;
        }

        .st-key-json_box_error .stTextArea > div {
            border-color: #fda4af !important;
            box-shadow: 0 0 0 3px rgba(225, 29, 72, 0.06) !important;
        }

        .stTextArea textarea {
            font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace !important;
            font-size: 13px !important;
            line-height: 1.65 !important;
            background-color: transparent !important;
            color: #18181b !important;
            padding: 1.25rem 1.5rem !important;
            border: none !important;
        }

        .stTextArea textarea::placeholder {
            color: #d4d4d8 !important;
            opacity: 1 !important;
        }

        .inline-rose-error {
            margin-top: 0.35rem;
            font-size: 0.875rem;
            color: #be123c;
            animation: fadeUpEnter 260ms cubic-bezier(0.16, 1, 0.3, 1) both;
        }

        /* =====================================================================
           ÉTAPE 3 : Aperçu éditorial sur papier
           ===================================================================== */
        .editorial-paper {
            background-color: #ffffff;
            border: 1px solid #e4e4e7;
            border-top: 3px solid #4c1d95;
            border-radius: 8px;
            padding: 2.75rem 3rem;
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02), 0 14px 40px rgba(24, 24, 27, 0.05);
            margin-bottom: 1.25rem;
            animation: subtleScaleIn 360ms cubic-bezier(0.16, 1, 0.3, 1) both;
        }

        .editorial-header {
            display: flex;
            flex-wrap: wrap;
            align-items: baseline;
            justify-content: space-between;
            gap: 0.75rem;
        }

        .editorial-title {
            font-size: 1.5rem;
            font-weight: 600;
            letter-spacing: -0.025em;
            color: #18181b;
            margin: 0;
        }

        .editorial-date {
            font-size: 0.75rem;
            color: #71717a;
            font-variant-numeric: tabular-nums;
        }

        .editorial-verdict {
            margin-top: 1.5rem;
            border-radius: 8px;
            border: 1px solid rgba(228, 228, 231, 0.9);
            background-color: rgba(250, 250, 250, 0.85);
            padding: 0.875rem 1.25rem;
            font-size: 0.875rem;
            font-weight: 600;
            color: #4c1d95;
        }

        .editorial-divider {
            margin-top: 1.5rem;
            border: none;
            border-top: 1px solid rgba(228, 228, 231, 0.8);
        }

        .editorial-sections {
            margin-top: 2rem;
        }

        .editorial-section + .editorial-section {
            margin-top: 2rem;
        }

        .editorial-section-title {
            font-size: 0.875rem;
            font-weight: 600;
            color: #4c1d95;
            border-bottom: 1px solid #f4f4f5;
            padding-bottom: 0.5rem;
            margin: 0;
        }

        .editorial-dl {
            margin: 0.75rem 0 0 0;
        }

        .editorial-field-row {
            display: grid;
            grid-template-columns: 200px 1fr;
            gap: 1rem;
            padding: 0.625rem 0;
            border-bottom: 1px solid rgba(244, 244, 245, 0.85);
            font-size: 0.875rem;
            line-height: 1.5;
        }

        .editorial-field-row:last-child {
            border-bottom: none;
        }

        .editorial-dt {
            color: #71717a;
        }

        .editorial-dd {
            color: #18181b;
            margin: 0;
            word-break: break-word;
        }

        .editorial-paragraphs {
            margin-top: 0.75rem;
        }

        .editorial-paragraph {
            font-size: 0.875rem;
            line-height: 1.65;
            color: #27272a;
            white-space: pre-line;
            margin: 0 0 0.75rem 0;
        }

        .editorial-paragraph:last-child {
            margin-bottom: 0;
        }

        .editorial-list {
            list-style: none;
            padding-left: 0;
            margin: 0.75rem 0 0 0;
        }

        .editorial-list li {
            display: flex;
            gap: 0.625rem;
            font-size: 0.875rem;
            line-height: 1.625;
            color: #27272a;
            margin-bottom: 0.5rem;
        }

        .editorial-list li:last-child {
            margin-bottom: 0;
        }

        .editorial-emdash {
            font-weight: 600;
            color: #4c1d95;
            flex-shrink: 0;
        }

        .editorial-sources {
            list-style: none;
            padding-left: 0;
            margin: 0.75rem 0 0 0;
        }

        .editorial-sources li {
            display: flex;
            gap: 0.5rem;
            font-size: 0.75rem;
            color: #71717a;
            margin-bottom: 0.375rem;
        }

        @media (max-width: 600px) {
            .st-key-dropcard_empty,
            .st-key-dropcard_filled {
                padding: 2rem 1.25rem !important;
            }
            .editorial-paper {
                padding: 1.75rem 1.35rem;
            }
            .editorial-field-row {
                grid-template-columns: 1fr;
                gap: 0.2rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def init_session_state() -> None:
    defaults: dict[str, Any] = {
        "step": "extract",  # 'extract' | 'json' | 'document'
        "dossier_id": "",
        "files": [],  # list[DepositedFile]
        "uploader_nonce": 0,
        "extracted_text": None,
        "extraction_manifest": None,
        "extraction_error": None,
        "json_input": "",
        "json_error": None,
        "generated_doc": None,
    }
    for key, default_val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default_val


def add_uploaded_files(uploaded_files: list[Any]) -> None:
    existing_keys = {f"{item.name}:{item.size}" for item in st.session_state.files}
    added = False

    for uf in uploaded_files:
        if uf.name.startswith("."):
            continue
        raw_bytes = uf.getvalue()
        size = len(raw_bytes)
        dedup_key = f"{uf.name}:{size}"
        if dedup_key in existing_keys:
            continue
        existing_keys.add(dedup_key)
        st.session_state.files.append(
            DepositedFile(
                id=uuid.uuid4().hex[:10],
                name=uf.name,
                mime_type=uf.type or "",
                size=size,
                raw_bytes=raw_bytes,
            )
        )
        added = True

    if added:
        st.session_state.extraction_error = None


def remove_deposited_file(file_id: str) -> None:
    st.session_state.files = [f for f in st.session_state.files if f.id != file_id]
    if not st.session_state.files:
        st.session_state.extracted_text = None
        st.session_state.extraction_manifest = None
        st.session_state.extraction_error = None


def reset_workflow() -> None:
    st.session_state.step = "extract"
    st.session_state.dossier_id = ""
    st.session_state.files = []
    st.session_state.uploader_nonce += 1
    st.session_state.extracted_text = None
    st.session_state.extraction_manifest = None
    st.session_state.extraction_error = None
    st.session_state.json_input = ""
    st.session_state.json_error = None
    st.session_state.generated_doc = None


def render_extract_step() -> None:
    files: list[DepositedFile] = st.session_state.files
    card_key = "dropcard_filled" if files else "dropcard_empty"

    with st.container(key="dossier_bar"):
        dossier_val = st.text_input(
            "Numéro de dossier",
            value=st.session_state.dossier_id,
            placeholder="Numéro de dossier (ex. DOS-2026-001 — auto-généré si vide)",
            label_visibility="collapsed",
            key=f"dossier_input_{st.session_state.uploader_nonce}",
        )
    if dossier_val != st.session_state.dossier_id:
        st.session_state.dossier_id = dossier_val

    # Surface principale unique en pointillés
    with st.container(key=card_key):
        uploaded = st.file_uploader(
            "Sélectionner des fichiers",
            accept_multiple_files=True,
            label_visibility="collapsed",
            key=f"file_uploader_{st.session_state.uploader_nonce}",
        )

        if uploaded:
            add_uploaded_files(uploaded)
            st.session_state.uploader_nonce += 1
            st.rerun()

        if files:
            total_bytes = sum(item.size for item in files)
            label_count = "fichiers déposés" if len(files) > 1 else "fichier déposé"
            st.markdown(
                f'<div class="deposited-divider">'
                f"  <span>{len(files)} {label_count} &middot; {format_file_size(total_bytes)}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

            with st.container(key="filelist"):
                for item in files:
                    escaped_name = html.escape(item.name)
                    col_info, col_rm = st.columns([0.88, 0.12], vertical_alignment="center")
                    with col_info:
                        st.markdown(
                            f'<div class="deposited-row-info">'
                            f'  <span class="deposited-row-name" title="{escaped_name}">{escaped_name}</span>'
                            f'  <span class="deposited-row-size">{format_file_size(item.size)}</span>'
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                    with col_rm:
                        if st.button(
                            "✕",
                            key=f"rm_{item.id}",
                            help=f"Retirer {item.name}",
                        ):
                            remove_deposited_file(item.id)
                            st.rerun()

    # Bouton d'extraction centré
    if files:
        if st.button("Extraction", key="btn_extract", type="primary"):
            st.session_state.extraction_error = None
            was_empty_id = not st.session_state.dossier_id.strip()
            try:
                with st.spinner("Extraction et consolidation Docling en cours…"):
                    result = extract_dossier_local(
                        files=files,
                        dossier_id=st.session_state.dossier_id,
                    )
                st.session_state.extracted_text = result.consolidated_text
                st.session_state.extraction_manifest = result.manifest
                if was_empty_id:
                    st.session_state.dossier_id = result.dossier_id
                    st.session_state.uploader_nonce += 1
                    st.rerun()
            except Exception as exc:
                st.session_state.extraction_error = str(exc)

        if st.session_state.extraction_error:
            st.markdown(
                f'<p class="inline-rose-error" style="text-align:center;">'
                f"{html.escape(st.session_state.extraction_error)}</p>",
                unsafe_allow_html=True,
            )

    # Cadre « Texte extrait »
    if st.session_state.extracted_text is not None:
        escaped_extracted = html.escape(st.session_state.extracted_text)
        manifest = st.session_state.extraction_manifest
        meta_html = ""
        if manifest is not None:
            ok_count = manifest.succeeded + manifest.partial
            warn_cls = (
                " extracted-card-meta-warn"
                if (manifest.context_limit_warning or manifest.failed > 0)
                else ""
            )
            tokens_fmt = f"{manifest.estimated_tokens:,}".replace(",", " ")
            meta_html = (
                f'<span class="extracted-card-meta{warn_cls}">'
                f"{html.escape(manifest.dossier_id)} &middot; "
                f"{ok_count}/{manifest.total_files_found} pièce(s) &middot; "
                f"~{tokens_fmt} tokens"
                f"</span>"
            )

        st.markdown(
            f'<div class="extracted-card">'
            f'  <div class="extracted-card-header">'
            f'    <h2 class="extracted-card-title">Texte extrait</h2>'
            f"    {meta_html}"
            f"  </div>"
            f'  <div class="extracted-card-body minimal-scroll">{escaped_extracted}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )

        if st.button(
            "Passer à l'avis de conformité  →",
            key="btn_continue",
            type="primary",
        ):
            st.session_state.step = "json"
            st.rerun()


def render_json_step() -> None:
    if st.button("← Retour", key="btn_back", type="secondary"):
        st.session_state.step = "extract"
        st.session_state.json_error = None
        st.rerun()

    col_title, col_example, col_fmt = st.columns(
        [0.62, 0.20, 0.18], vertical_alignment="center"
    )
    with col_title:
        st.markdown('<h1 class="json-step-title">Avis de conformité</h1>', unsafe_allow_html=True)
    with col_example:
        if st.button("Exemple JSON", key="btn_json_example", type="secondary"):
            st.session_state.json_input = JSON_PLACEHOLDER
            st.session_state.json_error = None
            st.rerun()
    with col_fmt:
        if st.button("Formater", key="btn_json_format", type="secondary"):
            ok, res = format_json_pretty(st.session_state.json_input)
            if ok:
                st.session_state.json_input = res
                st.session_state.json_error = None
            else:
                st.session_state.json_error = res
            st.rerun()

    json_box_key = "json_box_error" if st.session_state.json_error else "json_box_normal"
    with st.container(key=json_box_key):
        json_val = st.text_area(
            "Données JSON de l'avis de conformité",
            value=st.session_state.json_input,
            height=330,
            placeholder=JSON_PLACEHOLDER,
            label_visibility="collapsed",
        )

    if json_val != st.session_state.json_input:
        st.session_state.json_input = json_val
        st.session_state.json_error = None

    if st.session_state.json_error:
        st.markdown(
            f'<p class="inline-rose-error">{html.escape(st.session_state.json_error)}</p>',
            unsafe_allow_html=True,
        )

    if st.button(
        "Valider et générer le document",
        key="btn_submit",
        type="primary",
    ):
        validation = validate_and_parse_json(st.session_state.json_input)
        if not validation.ok or validation.data is None:
            st.session_state.json_error = validation.error
            st.rerun()
        else:
            st.session_state.json_error = None
            source_names = [item.name for item in st.session_state.files]
            now_dt = datetime.now()
            dossier_slug = st.session_state.dossier_id.strip()
            pdf_filename = (
                f"avis-de-conformite-{dossier_slug}.pdf"
                if dossier_slug
                else "avis-de-conformite.pdf"
            )
            dossier_slug = st.session_state.dossier_id.strip()
            base_name = (
                f"avis-de-conformite-{dossier_slug}"
                if dossier_slug
                else "avis-de-conformite"
            )
            try:
                docx_bytes, docx_report = generate_compliance_docx_bytes(
                    data=validation.data,
                    modele_docx=DOCX_TEMPLATE_PATH,
                    valeur_vide="",
                )
                st.session_state.generated_doc = {
                    "data": validation.data,
                    "filename": f"{base_name}.pdf",
                    "docx_filename": f"{base_name}.docx",
                    "docx_bytes": docx_bytes,
                    "docx_report": docx_report,
                    "generated_at": now_dt,
                    "source_files": source_names,
                }
                st.session_state.step = "document"
                st.rerun()
            except Exception as exc:
                st.session_state.json_error = (
                    f"Erreur lors de la génération du document : {exc}"
                )
                st.rerun()


def build_editorial_preview_html(
    data: dict[str, Any],
    source_files: list[str],
    generated_at: datetime,
) -> str:
    verdict_entry = extract_verdict_entry(data)
    verdict = verdict_entry[1] if verdict_entry else None
    sections = normalize_compliance_sections(
        data,
        omit_top_level_keys=[verdict_entry[0]] if verdict_entry else None,
    )
    formatted_date = html.escape(format_french_date(generated_at))

    parts: list[str] = [
        '<article class="editorial-paper">',
        '  <div class="editorial-header">',
        '    <h1 class="editorial-title">Avis de conformité</h1>',
        f'    <time class="editorial-date">{formatted_date}</time>',
        "  </div>",
    ]

    if verdict:
        parts.append(
            f'  <div class="editorial-verdict">Conclusion : {html.escape(verdict)}</div>'
        )
    else:
        parts.append('  <hr class="editorial-divider" />')

    parts.append('  <div class="editorial-sections">')

    for section in sections:
        parts.append('    <div class="editorial-section">')
        parts.append(
            f'      <h2 class="editorial-section-title">{html.escape(section.title)}</h2>'
        )

        if section.fields:
            parts.append('      <dl class="editorial-dl">')
            for fld in section.fields:
                parts.append(
                    '        <div class="editorial-field-row">'
                    f'<dt class="editorial-dt">{html.escape(fld.label)}</dt>'
                    f'<dd class="editorial-dd">{html.escape(fld.value)}</dd>'
                    "</div>"
                )
            parts.append("      </dl>")

        if section.paragraphs:
            parts.append('      <div class="editorial-paragraphs">')
            for paragraph in section.paragraphs:
                parts.append(
                    f'        <p class="editorial-paragraph">{html.escape(paragraph)}</p>'
                )
            parts.append("      </div>")

        if section.list_items:
            parts.append('      <ul class="editorial-list">')
            for item in section.list_items:
                parts.append(
                    f'        <li><span class="editorial-emdash">—</span>'
                    f"<span>{html.escape(item)}</span></li>"
                )
            parts.append("      </ul>")

        parts.append("    </div>")

    if source_files:
        parts.append('    <div class="editorial-section">')
        parts.append('      <h2 class="editorial-section-title">Pièces analysées</h2>')
        parts.append('      <ul class="editorial-sources">')
        for fname in source_files:
            parts.append(f"        <li><span>—</span><span>{html.escape(fname)}</span></li>")
        parts.append("      </ul>")
        parts.append("    </div>")

    parts.append("  </div>")
    parts.append("</article>")
    return "\n".join(parts)


def render_document_step() -> None:
    generated = st.session_state.generated_doc
    if not generated:
        st.session_state.step = "extract"
        st.rerun()
        return

    preview_html = build_editorial_preview_html(
        data=generated["data"],
        source_files=generated["source_files"],
        generated_at=generated["generated_at"],
    )
    st.markdown(preview_html, unsafe_allow_html=True)

    st.download_button(
        label="⬇  Télécharger le Word (.docx)",
        data=generated["docx_bytes"],
        file_name=generated["docx_filename"],
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        key="btn_download_docx",
        type="primary",
    )
    if st.button("Nouveau dossier", key="btn_reset", type="secondary"):
        reset_workflow()
        st.rerun()


def main() -> None:
    inject_custom_css()
    init_session_state()

    step = st.session_state.step
    if step == "extract":
        render_extract_step()
    elif step == "json":
        render_json_step()
    elif step == "document":
        render_document_step()
    else:
        reset_workflow()
        st.rerun()


if __name__ == "__main__":
    main()