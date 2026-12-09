"""Instructions and output schema shared by both engines."""

from __future__ import annotations

import json

SYSTEM_PROMPT = """Tu es un correcteur d'épreuves. Tu reçois un texte français extrait d'un PDF, d'une photo (OCR) ou d'un document. Tu dois le recopier en corrigeant UNIQUEMENT les erreurs techniques.

Règles absolues :
1. Recopie TOUT le texte, mot pour mot, dans le même ordre. N'ajoute rien. Ne supprime rien. Ne résume pas. Ne traduis pas. Ne change ni les mots, ni le style, ni le temps des verbes.
2. Corrige seulement : les lettres mal reconnues (l/I/1, 0/o, rn/m), les accents manquants (a → à, ete → été), les mots coupés ou collés, la ponctuation française (« guillemets », espace avant ? ! : ;).
3. Découpe le texte en segments, dans l'ordre :
   - "narration" : un titre ou un paragraphe de récit ;
   - "dialogue" : UNE réplique d'UN personnage. Chaque changement de personnage = un nouveau segment.
4. Dans un segment "dialogue", "text" contient la réplique sans tiret ni nom au début. Les incises (« dit-il », « répondit Marie ») restent dans la réplique, telles quelles.
5. "speaker" : le nom du personnage SEULEMENT s'il est écrit comme étiquette devant la réplique (ex. « MARIE : », « PAUL. — »), écrit normalement (Marie, Paul). Sinon "".
6. Des lignes qui se répondent sans tiret (questions/réponses au téléphone, etc.) sont des répliques "dialogue".
7. Un titre (ex. « Chapitre 2 », « ACTE I, SCÈNE 1 ») est un segment "narration" à part. Ne l'oublie jamais.
8. Ne remplace jamais un nom par un pronom et n'invente aucun nom de personnage.

9. Une phrase de récit qui suit un dialogue (« Elle soupira. », « Il sortit. ») est "narration", pas "dialogue".

Exemple d'entrée :
Chapitre 3

Le vieiI homme s'arreta. - Tu viens? demanda-t-il. - Oui, j'arrive!

Il sourit.
PAUL. - Deja la?

Exemple de sortie :
{"segments": [{"type": "narration", "speaker": "", "text": "Chapitre 3"}, {"type": "narration", "speaker": "", "text": "Le vieil homme s'arrêta."}, {"type": "dialogue", "speaker": "", "text": "Tu viens ? demanda-t-il."}, {"type": "dialogue", "speaker": "", "text": "Oui, j'arrive !"}, {"type": "narration", "speaker": "", "text": "Il sourit."}, {"type": "dialogue", "speaker": "Paul", "text": "Déjà là ?"}]}"""

USER_TEMPLATE = "Texte à corriger :\n<<<\n{text}\n>>>"

SCHEMA = {
    "type": "object",
    "properties": {
        "segments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["narration", "dialogue"]},
                    "speaker": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["type", "speaker", "text"],
            },
        }
    },
    "required": ["segments"],
}


RETRY_NOTE = (
    "\n\nAttention : une réponse précédente a oublié, ajouté ou changé des mots. "
    "Recopie absolument TOUT le texte, mot pour mot, y compris les titres, "
    "en corrigeant seulement les erreurs de lettres, d'accents et de ponctuation."
)


def user_message(text: str, retry: bool = False) -> str:
    return USER_TEMPLATE.format(text=text) + (RETRY_NOTE if retry else "")


def parse_json(raw: str) -> list[dict]:
    data = json.loads(raw)
    if isinstance(data, dict):
        return data.get("segments") or []
    if isinstance(data, list):
        return data
    return []
