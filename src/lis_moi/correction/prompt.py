"""Instructions and output schema shared by both engines.

The text is already cut into numbered pieces (units.py). The model only says who says each
piece: it never writes the text, so it cannot change, add or drop words."""

from __future__ import annotations

import json

NARRATOR = "Narrateur"
ANONYMOUS = "Personne"  # "Personne 1", "Personne 2", …
IGNORE = "Ignorer"  # page numbers, headers and footers left in the text

SYSTEM_PROMPT = """Tu prépares un texte français pour une lecture à voix haute à plusieurs voix : une voix pour le récit, une voix par personnage. Le texte est déjà découpé en morceaux numérotés [1], [2], etc. Pour CHAQUE morceau, dans l'ordre, tu dis qui le prononce. Tu ne recopies pas le texte.

Valeurs possibles pour "speaker" :
- "Narrateur" : le récit, les descriptions, les titres, et les incises comme « dit-il » ou « répondit la boulangère en souriant ».
- le nom d'un personnage, pour ce qu'il dit à voix haute. Utilise un nom seulement quand le texte montre clairement que c'est lui qui parle : une étiquette (« MARIE : »), une incise (« demanda Thomas »), le récit juste avant (« Claire décrocha. Allô ? »), ou l'autre personne qui l'appelle par son nom. Attention : « Bonjour Paul » est dit À Paul, donc ce n'est pas Paul qui parle.
- "Personne 1", "Personne 2", etc. quand on ne sait pas le nom. Garde toujours le même numéro pour la même personne.
- "Ignorer" : seulement un numéro de page, un en-tête ou un pied de page oublié dans le texte. Jamais un titre ni une phrase.

Comment repérer les répliques :
- Une réplique est une phrase dite par un personnage, avec ou sans tiret, guillemets ou retour à la ligne.
- Une question et sa réponse, un salut et sa réponse, une proposition et un refus : ce sont deux personnes différentes.
- Plusieurs morceaux qui se suivent dans la même réplique ont le même nom.
- Le récit au passé simple ou à l'imparfait (« Il ferma la fenêtre. », « Elle rangeait ses papiers. ») est "Narrateur", même au milieu d'un dialogue, même juste après une réplique.
- Les phrases d'une même réplique restent à la même personne : « Non. Je reste ici. » est dit par une seule personne.
- N'invente jamais un nom qui n'est pas écrit dans le texte.

Réponds avec un élément par morceau : {"labels": [{"n": 1, "speaker": "…"}, …]}.

Exemple 1 :
[1] LE RETOUR 12
[2] Chapitre 2

[3] On sonna. [4] Sophie alla ouvrir. [5] Julien ! [6] Te voilà enfin ! [7] Bonjour Sophie. [8] Tu as fait bon voyage ? [9] Très bon, merci, [10] répondit-il. [11] Et toi ? [12] Moi, ça va.

Réponse :
{"labels": [{"n": 1, "speaker": "Ignorer"}, {"n": 2, "speaker": "Narrateur"}, {"n": 3, "speaker": "Narrateur"}, {"n": 4, "speaker": "Narrateur"}, {"n": 5, "speaker": "Sophie"}, {"n": 6, "speaker": "Sophie"}, {"n": 7, "speaker": "Julien"}, {"n": 8, "speaker": "Sophie"}, {"n": 9, "speaker": "Julien"}, {"n": 10, "speaker": "Narrateur"}, {"n": 11, "speaker": "Julien"}, {"n": 12, "speaker": "Sophie"}]}

Exemple 2 :
[1] Tu viens ce soir ? [2] Non, je suis fatigué. [3] Dommage. [4] Il haussa les épaules.

Réponse :
{"labels": [{"n": 1, "speaker": "Personne 1"}, {"n": 2, "speaker": "Personne 2"}, {"n": 3, "speaker": "Personne 1"}, {"n": 4, "speaker": "Narrateur"}]}"""

USER_TEMPLATE = "Morceaux numérotés de 1 à {count} :\n<<<\n{text}\n>>>"

CONTEXT_NOTE = (
    "\n\nCe texte continue un passage déjà attribué, qui se terminait ainsi :\n{context}\n"
    "Garde les mêmes noms et numéros pour les mêmes personnes."
)

RETRY_NOTE = "\n\nAttention : donne bien un élément pour CHACUN des {count} morceaux, de 1 à {count}, dans l'ordre."

SCHEMA = {
    "type": "object",
    "properties": {
        "labels": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer"},
                    "speaker": {"type": "string"},
                },
                "required": ["n", "speaker"],
            },
        }
    },
    "required": ["labels"],
}


NAMES_NOTE = "\n\nNoms de personnes présents dans le texte : {names}."


def user_message(
    numbered_text: str, count: int, context: str = "", retry: bool = False, names: list[str] | tuple[str, ...] = ()
) -> str:
    msg = USER_TEMPLATE.format(count=count, text=numbered_text)
    if names:
        msg += NAMES_NOTE.format(names=", ".join(names))
    if context:
        msg += CONTEXT_NOTE.format(context=context)
    return msg + (RETRY_NOTE.format(count=count) if retry else "")


def parse_json(raw: str) -> list[dict]:
    """The labels of an answer; tolerates text or a ```json fence around the JSON."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start = min((i for i in (raw.find("{"), raw.find("[")) if i >= 0), default=-1)
        end = max(raw.rfind("}"), raw.rfind("]"))
        if start < 0 or end < start:
            raise
        data = json.loads(raw[start : end + 1])
    if isinstance(data, dict):
        return data.get("labels") or data.get("segments") or []
    if isinstance(data, list):
        return data
    return []
