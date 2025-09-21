# coding: utf-8
"""
Internationalization (i18n) service for ScrapyDash
Provides multi-language support using FastAPI-Babel
"""

import os
import json
from typing import Optional, Dict, Any, List
from pathlib import Path
from fastapi import Request
# from fastapi_babel import Babel, BabelConfigs, _  # Disabled for now
from babel import Locale
from babel.core import get_global


class I18nService:
    """Internationalization service for ScrapyDash"""

    def __init__(self, app, default_locale: str = "en", supported_locales: List[str] = None):
        self.app = app
        self.default_locale = default_locale
        self.supported_locales = supported_locales or ["en", "it", "es", "fr", "de", "zh", "ja"]
        self.babel = None
        self.translations_dir = Path(__file__).parent / "translations"

        # Initialize Babel configuration
        self._setup_babel()

    def _setup_babel(self):
        """Setup Babel configuration for FastAPI"""
        # Simplified approach - don't use FastAPI-Babel for now
        # We'll use our own translation system
        self.babel = None

        # Create translations directory if it doesn't exist
        self.translations_dir.mkdir(exist_ok=True)
        print(f"I18n service initialized with translations directory: {self.translations_dir}")

    def get_locale_from_request(self, request: Request) -> str:
        """Get locale from request (cookies, headers, or session)"""
        # Check for locale in cookies first
        locale = request.cookies.get("locale")
        if locale and locale in self.supported_locales:
            return locale

        # Check for locale in session (if using sessions)
        if hasattr(request.state, "session"):
            locale = request.state.session.get("locale")
            if locale and locale in self.supported_locales:
                return locale

        # Check Accept-Language header
        accept_language = request.headers.get("accept-language", "")
        if accept_language:
            # Parse Accept-Language header
            languages = []
            for item in accept_language.split(","):
                if ";" in item:
                    lang, priority = item.split(";", 1)
                    try:
                        priority = float(priority.split("=", 1)[1])
                    except (IndexError, ValueError):
                        priority = 1.0
                else:
                    lang, priority = item, 1.0

                lang = lang.strip().lower()
                if lang and lang != "*":
                    languages.append((priority, lang))

            # Sort by priority and find supported language
            languages.sort(reverse=True)
            for _, lang in languages:
                # Check exact match first
                if lang in self.supported_locales:
                    return lang

                # Check language prefix (e.g., 'en-US' -> 'en')
                lang_prefix = lang.split("-")[0]
                if lang_prefix in self.supported_locales:
                    return lang_prefix

        return self.default_locale

    def get_supported_languages(self) -> Dict[str, Dict[str, str]]:
        """Get supported languages with their display names"""
        languages = {}

        for locale_code in self.supported_locales:
            try:
                locale = Locale.parse(locale_code)
                languages[locale_code] = {
                    "code": locale_code,
                    "name": locale.display_name,
                    "english_name": locale.english_name,
                    "native_name": locale.get_display_name(locale)
                }
            except Exception:
                # Fallback for unknown locales
                languages[locale_code] = {
                    "code": locale_code,
                    "name": locale_code.upper(),
                    "english_name": locale_code.upper(),
                    "native_name": locale_code.upper()
                }

        return languages

    def get_language_choices(self) -> List[Dict[str, str]]:
        """Get language choices for UI dropdown"""
        choices = []
        languages = self.get_supported_languages()

        for code, info in languages.items():
            choices.append({
                "value": code,
                "label": f"{info['native_name']} ({info['english_name']})",
                "flag": self._get_flag_emoji(code)
            })

        return sorted(choices, key=lambda x: x["label"])

    def _get_flag_emoji(self, locale_code: str) -> str:
        """Get flag emoji for locale"""
        flag_map = {
            "en": "🇺🇸",
            "it": "🇮🇹",
            "es": "🇪🇸",
            "fr": "🇫🇷",
            "de": "🇩🇪",
            "zh": "🇨🇳",
            "ja": "🇯🇵",
            "pt": "🇵🇹",
            "ru": "🇷🇺",
            "ko": "🇰🇷",
            "ar": "🇸🇦",
            "hi": "🇮🇳",
            "nl": "🇳🇱",
            "sv": "🇸🇪",
            "no": "🇳🇴",
            "da": "🇩🇰",
            "fi": "🇫🇮",
            "pl": "🇵🇱",
            "tr": "🇹🇷",
            "th": "🇹🇭",
            "vi": "🇻🇳"
        }
        return flag_map.get(locale_code, "🌐")

    def create_babel_config(self) -> str:
        """Create babel.cfg configuration file"""
        config_content = """[python: **.py]
[jinja2: **/templates/**.html]
extensions=jinja2.ext.autoescape,jinja2.ext.with_
"""
        config_path = Path(__file__).parent / "babel.cfg"
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(config_content)

        return str(config_path)

    def extract_messages(self) -> str:
        """Extract messages for translation (pybabel extract)"""
        # This would typically be run as a CLI command
        pot_file = self.translations_dir / "messages.pot"

        # Create basic POT file structure
        pot_content = '''# ScrapyDash Translation Template
# Copyright (C) 2024 ScrapyDash
# This file is distributed under the same license as the ScrapyDash project.
#
#, fuzzy
msgid ""
msgstr ""
"Project-Id-Version: ScrapyDash 1.6.0\\n"
"Report-Msgid-Bugs-To: \\n"
"POT-Creation-Date: 2024-01-01 12:00+0000\\n"
"PO-Revision-Date: YEAR-MO-DA HO:MI+ZONE\\n"
"Last-Translator: FULL NAME <EMAIL@ADDRESS>\\n"
"Language-Team: LANGUAGE <LL@li.org>\\n"
"MIME-Version: 1.0\\n"
"Content-Type: text/plain; charset=utf-8\\n"
"Content-Transfer-Encoding: 8bit\\n"
"Generated-By: ScrapyDash i18n\\n"

# Common UI strings
msgid "Dashboard"
msgstr ""

msgid "Jobs"
msgstr ""

msgid "Spiders"
msgstr ""

msgid "Logs"
msgstr ""

msgid "Deploy"
msgstr ""

msgid "Settings"
msgstr ""

msgid "Reports"
msgstr ""

msgid "Analytics"
msgstr ""

msgid "Users"
msgstr ""

msgid "Language"
msgstr ""

msgid "English"
msgstr ""

msgid "Italian"
msgstr ""

msgid "Spanish"
msgstr ""

msgid "French"
msgstr ""

msgid "German"
msgstr ""

msgid "Chinese"
msgstr ""

msgid "Japanese"
msgstr ""

msgid "Running"
msgstr ""

msgid "Finished"
msgstr ""

msgid "Failed"
msgstr ""

msgid "Pending"
msgstr ""

msgid "Start"
msgstr ""

msgid "Stop"
msgstr ""

msgid "Cancel"
msgstr ""

msgid "Delete"
msgstr ""

msgid "Edit"
msgstr ""

msgid "View"
msgstr ""

msgid "Save"
msgstr ""

msgid "Close"
msgstr ""

msgid "Back"
msgstr ""

msgid "Next"
msgstr ""

msgid "Previous"
msgstr ""

msgid "Search"
msgstr ""

msgid "Filter"
msgstr ""

msgid "Export"
msgstr ""

msgid "Import"
msgstr ""

msgid "Download"
msgstr ""

msgid "Upload"
msgstr ""

msgid "Project"
msgstr ""

msgid "Spider"
msgstr ""

msgid "Node"
msgstr ""

msgid "Status"
msgstr ""

msgid "Duration"
msgstr ""

msgid "Items"
msgstr ""

msgid "Errors"
msgstr ""

msgid "Warnings"
msgstr ""

msgid "Log"
msgstr ""

msgid "Performance"
msgstr ""

msgid "Memory"
msgstr ""

msgid "CPU"
msgstr ""

msgid "Network"
msgstr ""

msgid "Time"
msgstr ""

msgid "Date"
msgstr ""

msgid "Size"
msgstr ""

msgid "Total"
msgstr ""

msgid "Average"
msgstr ""

msgid "Maximum"
msgstr ""

msgid "Minimum"
msgstr ""

msgid "Count"
msgstr ""

msgid "Success Rate"
msgstr ""

msgid "Error Rate"
msgstr ""

msgid "Load More"
msgstr ""

msgid "Refresh"
msgstr ""

msgid "Auto Refresh"
msgstr ""

msgid "Real Time"
msgstr ""

msgid "Last Updated"
msgstr ""
'''

        with open(pot_file, "w", encoding="utf-8") as f:
            f.write(pot_content)

        return str(pot_file)

    def init_locale(self, locale_code: str) -> str:
        """Initialize a new locale translation file"""
        locale_dir = self.translations_dir / locale_code / "LC_MESSAGES"
        locale_dir.mkdir(parents=True, exist_ok=True)

        po_file = locale_dir / "messages.po"

        # Create basic PO file with translations
        translations = self._get_basic_translations(locale_code)

        po_content = f'''# ScrapyDash {locale_code.upper()} Translation
# Copyright (C) 2024 ScrapyDash
# This file is distributed under the same license as the ScrapyDash project.
#
msgid ""
msgstr ""
"Project-Id-Version: ScrapyDash 1.6.0\\n"
"Report-Msgid-Bugs-To: \\n"
"POT-Creation-Date: 2024-01-01 12:00+0000\\n"
"PO-Revision-Date: 2024-01-01 12:00+0000\\n"
"Last-Translator: ScrapyDash Team\\n"
"Language-Team: {locale_code.upper()} <team@scrapydash.org>\\n"
"Language: {locale_code}\\n"
"MIME-Version: 1.0\\n"
"Content-Type: text/plain; charset=utf-8\\n"
"Content-Transfer-Encoding: 8bit\\n"
"Generated-By: ScrapyDash i18n\\n"

'''

        for msgid, msgstr in translations.items():
            po_content += f'msgid "{msgid}"\nmsgstr "{msgstr}"\n\n'

        with open(po_file, "w", encoding="utf-8") as f:
            f.write(po_content)

        return str(po_file)

    def _get_basic_translations(self, locale_code: str) -> Dict[str, str]:
        """Get basic translations for a locale"""
        translations = {
            "it": {
                "Dashboard": "Dashboard",
                "Jobs": "Lavori",
                "Spiders": "Spider",
                "Logs": "Log",
                "Deploy": "Distribuire",
                "Settings": "Impostazioni",
                "Reports": "Rapporti",
                "Analytics": "Analisi",
                "Users": "Utenti",
                "Language": "Lingua",
                "English": "Inglese",
                "Italian": "Italiano",
                "Spanish": "Spagnolo",
                "French": "Francese",
                "German": "Tedesco",
                "Chinese": "Cinese",
                "Japanese": "Giapponese",
                "Running": "In esecuzione",
                "Finished": "Completato",
                "Failed": "Fallito",
                "Pending": "In attesa",
                "Start": "Avvia",
                "Stop": "Ferma",
                "Cancel": "Annulla",
                "Delete": "Elimina",
                "Edit": "Modifica",
                "View": "Visualizza",
                "Save": "Salva",
                "Close": "Chiudi",
                "Back": "Indietro",
                "Next": "Avanti",
                "Previous": "Precedente",
                "Search": "Cerca",
                "Filter": "Filtra",
                "Export": "Esporta",
                "Import": "Importa",
                "Download": "Scarica",
                "Upload": "Carica",
                "Project": "Progetto",
                "Spider": "Spider",
                "Node": "Nodo",
                "Status": "Stato",
                "Duration": "Durata",
                "Items": "Elementi",
                "Errors": "Errori",
                "Warnings": "Avvisi",
                "Log": "Log",
                "Performance": "Prestazioni",
                "Memory": "Memoria",
                "CPU": "CPU",
                "Network": "Rete",
                "Time": "Tempo",
                "Date": "Data",
                "Size": "Dimensione",
                "Total": "Totale",
                "Average": "Media",
                "Maximum": "Massimo",
                "Minimum": "Minimo",
                "Count": "Conteggio",
                "Success Rate": "Tasso di successo",
                "Error Rate": "Tasso di errore",
                "Load More": "Carica altro",
                "Refresh": "Aggiorna",
                "Auto Refresh": "Aggiornamento automatico",
                "Real Time": "Tempo reale",
                "Last Updated": "Ultimo aggiornamento"
            },
            "es": {
                "Dashboard": "Panel",
                "Jobs": "Trabajos",
                "Spiders": "Arañas",
                "Logs": "Registros",
                "Deploy": "Desplegar",
                "Settings": "Configuración",
                "Reports": "Informes",
                "Analytics": "Análisis",
                "Users": "Usuarios",
                "Language": "Idioma",
                "English": "Inglés",
                "Italian": "Italiano",
                "Spanish": "Español",
                "French": "Francés",
                "German": "Alemán",
                "Chinese": "Chino",
                "Japanese": "Japonés",
                "Running": "Ejecutándose",
                "Finished": "Terminado",
                "Failed": "Fallido",
                "Pending": "Pendiente",
                "Start": "Iniciar",
                "Stop": "Detener",
                "Cancel": "Cancelar",
                "Delete": "Eliminar",
                "Edit": "Editar",
                "View": "Ver",
                "Save": "Guardar",
                "Close": "Cerrar",
                "Back": "Atrás",
                "Next": "Siguiente",
                "Previous": "Anterior",
                "Search": "Buscar",
                "Filter": "Filtrar",
                "Export": "Exportar",
                "Import": "Importar",
                "Download": "Descargar",
                "Upload": "Subir",
                "Project": "Proyecto",
                "Spider": "Araña",
                "Node": "Nodo",
                "Status": "Estado",
                "Duration": "Duración",
                "Items": "Elementos",
                "Errors": "Errores",
                "Warnings": "Advertencias",
                "Log": "Registro",
                "Performance": "Rendimiento",
                "Memory": "Memoria",
                "CPU": "CPU",
                "Network": "Red",
                "Time": "Tiempo",
                "Date": "Fecha",
                "Size": "Tamaño",
                "Total": "Total",
                "Average": "Promedio",
                "Maximum": "Máximo",
                "Minimum": "Mínimo",
                "Count": "Contar",
                "Success Rate": "Tasa de éxito",
                "Error Rate": "Tasa de error",
                "Load More": "Cargar más",
                "Refresh": "Actualizar",
                "Auto Refresh": "Actualización automática",
                "Real Time": "Tiempo real",
                "Last Updated": "Última actualización"
            },
            "fr": {
                "Dashboard": "Tableau de bord",
                "Jobs": "Tâches",
                "Spiders": "Araignées",
                "Logs": "Journaux",
                "Deploy": "Déployer",
                "Settings": "Paramètres",
                "Reports": "Rapports",
                "Analytics": "Analyses",
                "Users": "Utilisateurs",
                "Language": "Langue",
                "English": "Anglais",
                "Italian": "Italien",
                "Spanish": "Espagnol",
                "French": "Français",
                "German": "Allemand",
                "Chinese": "Chinois",
                "Japanese": "Japonais",
                "Running": "En cours",
                "Finished": "Terminé",
                "Failed": "Échoué",
                "Pending": "En attente",
                "Start": "Démarrer",
                "Stop": "Arrêter",
                "Cancel": "Annuler",
                "Delete": "Supprimer",
                "Edit": "Modifier",
                "View": "Afficher",
                "Save": "Enregistrer",
                "Close": "Fermer",
                "Back": "Retour",
                "Next": "Suivant",
                "Previous": "Précédent",
                "Search": "Rechercher",
                "Filter": "Filtrer",
                "Export": "Exporter",
                "Import": "Importer",
                "Download": "Télécharger",
                "Upload": "Téléverser",
                "Project": "Projet",
                "Spider": "Araignée",
                "Node": "Nœud",
                "Status": "Statut",
                "Duration": "Durée",
                "Items": "Éléments",
                "Errors": "Erreurs",
                "Warnings": "Avertissements",
                "Log": "Journal",
                "Performance": "Performance",
                "Memory": "Mémoire",
                "CPU": "CPU",
                "Network": "Réseau",
                "Time": "Temps",
                "Date": "Date",
                "Size": "Taille",
                "Total": "Total",
                "Average": "Moyenne",
                "Maximum": "Maximum",
                "Minimum": "Minimum",
                "Count": "Compter",
                "Success Rate": "Taux de réussite",
                "Error Rate": "Taux d'erreur",
                "Load More": "Charger plus",
                "Refresh": "Actualiser",
                "Auto Refresh": "Actualisation automatique",
                "Real Time": "Temps réel",
                "Last Updated": "Dernière mise à jour"
            },
            "de": {
                "Dashboard": "Dashboard",
                "Jobs": "Jobs",
                "Spiders": "Spinnen",
                "Logs": "Protokolle",
                "Deploy": "Bereitstellen",
                "Settings": "Einstellungen",
                "Reports": "Berichte",
                "Analytics": "Analysen",
                "Users": "Benutzer",
                "Language": "Sprache",
                "English": "Englisch",
                "Italian": "Italienisch",
                "Spanish": "Spanisch",
                "French": "Französisch",
                "German": "Deutsch",
                "Chinese": "Chinesisch",
                "Japanese": "Japanisch",
                "Running": "Läuft",
                "Finished": "Beendet",
                "Failed": "Fehlgeschlagen",
                "Pending": "Ausstehend",
                "Start": "Starten",
                "Stop": "Stoppen",
                "Cancel": "Abbrechen",
                "Delete": "Löschen",
                "Edit": "Bearbeiten",
                "View": "Anzeigen",
                "Save": "Speichern",
                "Close": "Schließen",
                "Back": "Zurück",
                "Next": "Weiter",
                "Previous": "Vorherige",
                "Search": "Suchen",
                "Filter": "Filtern",
                "Export": "Exportieren",
                "Import": "Importieren",
                "Download": "Herunterladen",
                "Upload": "Hochladen",
                "Project": "Projekt",
                "Spider": "Spinne",
                "Node": "Knoten",
                "Status": "Status",
                "Duration": "Dauer",
                "Items": "Elemente",
                "Errors": "Fehler",
                "Warnings": "Warnungen",
                "Log": "Protokoll",
                "Performance": "Leistung",
                "Memory": "Speicher",
                "CPU": "CPU",
                "Network": "Netzwerk",
                "Time": "Zeit",
                "Date": "Datum",
                "Size": "Größe",
                "Total": "Gesamt",
                "Average": "Durchschnitt",
                "Maximum": "Maximum",
                "Minimum": "Minimum",
                "Count": "Anzahl",
                "Success Rate": "Erfolgsrate",
                "Error Rate": "Fehlerrate",
                "Load More": "Mehr laden",
                "Refresh": "Aktualisieren",
                "Auto Refresh": "Automatische Aktualisierung",
                "Real Time": "Echtzeit",
                "Last Updated": "Zuletzt aktualisiert"
            },
            "zh": {
                "Dashboard": "仪表板",
                "Jobs": "作业",
                "Spiders": "爬虫",
                "Logs": "日志",
                "Deploy": "部署",
                "Settings": "设置",
                "Reports": "报告",
                "Analytics": "分析",
                "Users": "用户",
                "Language": "语言",
                "English": "英语",
                "Italian": "意大利语",
                "Spanish": "西班牙语",
                "French": "法语",
                "German": "德语",
                "Chinese": "中文",
                "Japanese": "日语",
                "Running": "运行中",
                "Finished": "已完成",
                "Failed": "失败",
                "Pending": "等待中",
                "Start": "开始",
                "Stop": "停止",
                "Cancel": "取消",
                "Delete": "删除",
                "Edit": "编辑",
                "View": "查看",
                "Save": "保存",
                "Close": "关闭",
                "Back": "返回",
                "Next": "下一个",
                "Previous": "上一个",
                "Search": "搜索",
                "Filter": "筛选",
                "Export": "导出",
                "Import": "导入",
                "Download": "下载",
                "Upload": "上传",
                "Project": "项目",
                "Spider": "爬虫",
                "Node": "节点",
                "Status": "状态",
                "Duration": "持续时间",
                "Items": "项目",
                "Errors": "错误",
                "Warnings": "警告",
                "Log": "日志",
                "Performance": "性能",
                "Memory": "内存",
                "CPU": "CPU",
                "Network": "网络",
                "Time": "时间",
                "Date": "日期",
                "Size": "大小",
                "Total": "总计",
                "Average": "平均",
                "Maximum": "最大",
                "Minimum": "最小",
                "Count": "计数",
                "Success Rate": "成功率",
                "Error Rate": "错误率",
                "Load More": "加载更多",
                "Refresh": "刷新",
                "Auto Refresh": "自动刷新",
                "Real Time": "实时",
                "Last Updated": "最后更新"
            },
            "ja": {
                "Dashboard": "ダッシュボード",
                "Jobs": "ジョブ",
                "Spiders": "スパイダー",
                "Logs": "ログ",
                "Deploy": "デプロイ",
                "Settings": "設定",
                "Reports": "レポート",
                "Analytics": "分析",
                "Users": "ユーザー",
                "Language": "言語",
                "English": "英語",
                "Italian": "イタリア語",
                "Spanish": "スペイン語",
                "French": "フランス語",
                "German": "ドイツ語",
                "Chinese": "中国語",
                "Japanese": "日本語",
                "Running": "実行中",
                "Finished": "完了",
                "Failed": "失敗",
                "Pending": "待機中",
                "Start": "開始",
                "Stop": "停止",
                "Cancel": "キャンセル",
                "Delete": "削除",
                "Edit": "編集",
                "View": "表示",
                "Save": "保存",
                "Close": "閉じる",
                "Back": "戻る",
                "Next": "次へ",
                "Previous": "前へ",
                "Search": "検索",
                "Filter": "フィルター",
                "Export": "エクスポート",
                "Import": "インポート",
                "Download": "ダウンロード",
                "Upload": "アップロード",
                "Project": "プロジェクト",
                "Spider": "スパイダー",
                "Node": "ノード",
                "Status": "ステータス",
                "Duration": "期間",
                "Items": "アイテム",
                "Errors": "エラー",
                "Warnings": "警告",
                "Log": "ログ",
                "Performance": "パフォーマンス",
                "Memory": "メモリ",
                "CPU": "CPU",
                "Network": "ネットワーク",
                "Time": "時間",
                "Date": "日付",
                "Size": "サイズ",
                "Total": "合計",
                "Average": "平均",
                "Maximum": "最大",
                "Minimum": "最小",
                "Count": "カウント",
                "Success Rate": "成功率",
                "Error Rate": "エラー率",
                "Load More": "もっと読み込む",
                "Refresh": "更新",
                "Auto Refresh": "自動更新",
                "Real Time": "リアルタイム",
                "Last Updated": "最終更新"
            }
        }

        return translations.get(locale_code, {})


# Global i18n service instance
i18n_service = None

def get_i18n() -> I18nService:
    """Get the global i18n service instance"""
    global i18n_service
    if i18n_service is None:
        raise RuntimeError("I18n service not initialized. Call setup_i18n() first.")
    return i18n_service

def setup_i18n(app) -> I18nService:
    """Setup internationalization for the FastAPI app"""
    global i18n_service

    i18n_service = I18nService(
        app=app,
        default_locale="en",
        supported_locales=["en", "it", "es", "fr", "de", "zh", "ja"]
    )

    # Extract messages and create initial translation files
    i18n_service.extract_messages()

    for locale in i18n_service.supported_locales:
        if locale != "en":  # Skip default locale
            i18n_service.init_locale(locale)

    return i18n_service

def get_locale_from_request(request: Request) -> str:
    """Get current locale from request"""
    if i18n_service:
        return i18n_service.get_locale_from_request(request)
    return "en"

# Translation helper function (can be used in templates)
def translate(message: str, locale: str = None) -> str:
    """Translate a message to the specified locale"""
    # This is a simplified version - in production you'd use actual .mo files
    if not locale or locale == "en":
        return message

    if i18n_service:
        translations = i18n_service._get_basic_translations(locale)
        return translations.get(message, message)

    return message