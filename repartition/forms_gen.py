"""Génération d'un Google Form (script Apps Script) pour collecter les préférences des étudiants."""
from __future__ import annotations

import json
from pathlib import Path

from .config import Config

GRID_TITLE = "Choix par ordre de préférences"


def _js(value) -> str:
    """Littéral JavaScript sûr (guillemets, apostrophes, antislashs, sauts de ligne échappés)."""
    s = json.dumps(value, ensure_ascii=False)
    return s.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def build_apps_script(cfg: Config, form_title: str | None = None, description: str | None = None,
                      require_login: bool = True) -> str:
    n = cfg.n_prefs
    title = form_title or f"{cfg.title} – préférences"
    intro = (f"Classez vos {n} groupes préférés par ordre de préférence (Choix 1 = votre premier choix). "
             f"Chaque groupe ne peut être choisi qu'une seule fois.")
    desc = f"{description.strip()}\n\n{intro}" if description and description.strip() else intro
    rows = ", ".join(_js(f"Choix {k}") for k in range(1, n + 1))
    cols = ",\n    ".join(_js(g) for g in cfg.group_names)
    login = ""
    if require_login:
        login = """  try {
    form.setRequireLogin(true);
  } catch (e) {
    Logger.log("Avertissement : setRequireLogin(true) n'est pas disponible (compte Google Workspace requis) : " + e);
  }
"""
    return f"""// =====================================================================================
// Génération du formulaire Google de préférences (créé automatiquement)
//
// Mode d'emploi :
//   1. Ouvrez https://script.google.com et créez un « Nouveau projet ».
//   2. Remplacez tout le code par le contenu de ce fichier, puis enregistrez.
//   3. Sélectionnez la fonction « creerFormulaire » et cliquez sur « Exécuter ».
//   4. Autorisez l'accès lorsque Google le demande.
//   5. Ouvrez « Journal d'exécution » : les liens du formulaire (étudiants et édition) s'y affichent.
// =====================================================================================

function creerFormulaire() {{
  var form = FormApp.create({_js(title)});
  form.setDescription({_js(desc)});
  form.setCollectEmail(true);
  form.setLimitOneResponsePerUser(true);
{login}  form.setShowLinkToRespondAgain(false);

  form.addTextItem().setTitle("Numéro d'étudiant").setRequired(true);
  form.addTextItem().setTitle("Nom").setRequired(true);
  form.addTextItem().setTitle("Prénom").setRequired(true);

  var grille = form.addGridItem();
  grille.setTitle({_js(GRID_TITLE)})
    .setHelpText({_js(f"Choisissez {n} groupes différents, un par ligne.")})
    .setRows([{rows}])
    .setColumns([
    {cols}
    ])
    .setRequired(true)
    .setValidation(
      FormApp.createGridValidation()
        .setHelpText("Chaque groupe ne peut être choisi qu'une seule fois.")
        .requireLimitOneResponsePerColumn()
        .build()
    );

  Logger.log("Lien du formulaire (à envoyer aux étudiants) : " + form.getPublishedUrl());
  Logger.log("Lien d'édition (administrateur) : " + form.getEditUrl());
}}
"""


def build_guide(cfg: Config) -> str:
    n = cfg.n_prefs
    return f"""# Formulaire Google pour collecter les préférences

Ce guide explique comment créer le formulaire où chaque étudiant classe ses **{n} groupes préférés**
parmi {len(cfg.groups)} groupes. Le formulaire est une grille : une ligne par choix (Choix 1 … Choix {n}),
une colonne par groupe, avec **un seul groupe autorisé par colonne** : un même groupe ne peut donc pas être
choisi deux fois.

## Étapes

1. Ouvrez <https://script.google.com> puis cliquez sur **Nouveau projet**.
2. Supprimez le code existant et collez le contenu de `formulaire_google.gs`. Enregistrez.
3. Choisissez la fonction `creerFormulaire` dans la barre d'outils et cliquez sur **Exécuter**.
4. Autorisez l'accès demandé par Google (compte, Google Forms).
5. Ouvrez le **Journal d'exécution** : l'URL du formulaire et l'URL d'édition y sont affichées.
6. Envoyez l'URL du formulaire aux étudiants.

## Réglages à vérifier

Ouvrez le formulaire en édition (URL d'édition), onglet **Paramètres** :

- **Restreindre aux utilisateurs de l'organisation** (si disponible) ;
- **Collecter les adresses e-mail** : activé ;
- limiter à une réponse par personne : activé.

## Après les réponses

1. Dans le formulaire, onglet **Réponses**, ouvrez la feuille Google Sheets liée.
2. **Fichier > Télécharger > Microsoft Excel (.xlsx)**.
3. Chargez ce fichier dans l'application.

## Limites (à lire)

Les options Apps Script utilisées (limite d'une réponse par colonne de la grille, `setRequireLogin`)
ont été écrites d'après la référence Apps Script et **n'ont pas été exécutées** par l'assistant :
vérifiez le formulaire généré lors de la première utilisation (essayez de choisir deux fois le même groupe).

`setRequireLogin` nécessite un compte **Google Workspace** ; sinon, le script continue et le formulaire
collecte tout de même les adresses e-mail si les étudiants sont connectés à Google.
"""


def save_form_kit(directory: str | Path, cfg: Config, **kw) -> list[Path]:
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    gs = d / "formulaire_google.gs"
    md = d / "guide_formulaire_google.md"
    gs.write_text(build_apps_script(cfg, **kw), encoding="utf-8")
    md.write_text(build_guide(cfg), encoding="utf-8")
    return [gs, md]
