"""Thème visuel (feuille de style Qt)."""
BLUE = "#257de0"
BLUE_DARK = "#1b64be"
ORANGE = "#f47230"
TEXT = "#191919"
TEXT2 = "#666666"
BG = "#f5f7fa"
BORDER = "#d5dbe3"
GOOD = "#0a8a1f"
BAD = "#c4302b"

QSS = f"""
* {{ font-family: "Segoe UI", "Helvetica Neue", Arial; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QWidget#page {{ background: {BG}; }}
QLabel#title {{ font-size: 18pt; font-weight: 600; }}
QLabel#subtitle {{ color: {TEXT2}; }}
QLabel#hint {{ color: {TEXT2}; font-size: 9pt; }}
QFrame#card {{ background: white; border: 1px solid {BORDER}; border-radius: 8px; }}
QFrame#stepbar {{ background: white; border-bottom: 1px solid {BORDER}; }}
QLabel#step {{ color: {TEXT2}; padding: 10px 14px; }}
QLabel#stepActive {{ color: {BLUE}; font-weight: 600; padding: 10px 14px; border-bottom: 3px solid {BLUE}; }}
QLabel#stepDone {{ color: {GOOD}; padding: 10px 14px; }}
QPushButton {{ background: white; border: 1px solid {BORDER}; border-radius: 6px; padding: 7px 16px; }}
QPushButton:hover {{ border-color: {BLUE}; }}
QPushButton:disabled {{ color: #a0a7b0; background: #eef1f5; }}
QPushButton#primary {{ background: {BLUE}; color: white; border: 1px solid {BLUE_DARK}; font-weight: 600; }}
QPushButton#primary * {{ color: white; }}
QPushButton#primary:hover {{ background: {BLUE_DARK}; }}
QPushButton#primary:disabled {{ background: #a9c7ee; border-color: #a9c7ee; color: white; }}
QPushButton#big {{ padding: 22px 28px; font-size: 12pt; text-align: left; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox, QPlainTextEdit, QTextBrowser {{
    background: white; border: 1px solid {BORDER}; border-radius: 5px; padding: 4px 6px; }}
QTableWidget {{ background: white; border: 1px solid {BORDER}; gridline-color: #e8ecf1; }}
QHeaderView::section {{ background: #eaf1fb; border: none; border-bottom: 1px solid {BORDER}; padding: 6px; font-weight: 600; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 6px; background: white; top: -1px; }}
QTabBar::tab {{ padding: 8px 20px; background: #e9edf3; border: 1px solid {BORDER}; border-bottom: none;
    border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: white; color: {BLUE}; font-weight: 600; }}
QLabel#bannerOk {{ background: #e8f6ea; border: 1px solid #a9d9b0; border-radius: 6px; padding: 10px; color: #14532d; }}
QLabel#bannerWarn {{ background: #fff6e0; border: 1px solid #f0cf82; border-radius: 6px; padding: 10px; color: #6b4a00; }}
QLabel#bannerBad {{ background: #fdeceb; border: 1px solid #f2b8b5; border-radius: 6px; padding: 10px; color: #7f1d1d; }}
QLabel#bannerInfo {{ background: #eaf1fb; border: 1px solid #b6d5f8; border-radius: 6px; padding: 10px; color: #0e3d7e; }}
QLabel#dropzone {{ background: white; border: 2px dashed #9dc8f7; border-radius: 10px; padding: 28px; color: {TEXT2}; }}
QLabel#dropzoneHover {{ background: #eaf1fb; border: 2px dashed {BLUE}; border-radius: 10px; padding: 28px; color: {BLUE}; }}
QProgressBar {{ border: 1px solid {BORDER}; border-radius: 5px; background: white; text-align: center; height: 14px; }}
QProgressBar::chunk {{ background: {BLUE}; border-radius: 4px; }}
"""
