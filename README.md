# Lis-moi

**Français** · [English](#english)

Lis-moi est une application pour Mac qui lit à voix haute des textes en français, avec des voix
naturelles. Elle fonctionne entièrement **hors connexion** : rien n'est envoyé sur Internet.

Elle lit un texte avec une seule voix (mode **Narrateur**), ou attribue une voix différente à
chaque personnage d'un dialogue (mode **Dialogue**).

![Lis-moi lit un dialogue : la phrase en cours est surlignée en jaune](docs/screenshot.png)

## Utilisation

### Installer

1. Ouvrez le fichier **Lis-moi.dmg**.
2. Faites glisser **Lis-moi** sur le dossier **Applications**.
3. Ouvrez Lis-moi depuis le dossier Applications ou le Launchpad.

**La première fois, macOS peut bloquer l'application** avec un message comme « Impossible de
vérifier le développeur » ou « Apple n'a pas pu vérifier… ». L'application n'est pas vendue sur
l'App Store, ce message est donc normal. Pour l'ouvrir :

1. Fermez le message (cliquez sur **OK** ou **Terminé**, pas sur « Placer dans la corbeille »).
2. Ouvrez **Réglages Système → Confidentialité et sécurité**.
3. Descendez jusqu'à la section **Sécurité** : vous y verrez « Lis-moi a été bloquée… ».
   Cliquez sur **Ouvrir quand même**.
4. Confirmez avec votre mot de passe ou Touch ID, puis cliquez sur **Ouvrir**.

Vous n'aurez à le faire qu'une seule fois.

### Lire un texte

1. **Glissez un fichier** dans la fenêtre, ou cliquez sur **Ouvrir un fichier…**
   Formats acceptés : PDF, photos et images (PNG, JPG, HEIC…), Word (.docx), RTF, texte (.txt, .md).
   Vous pouvez aussi coller un texte directement (⌘V ou bouton **Coller le texte**).
2. Le texte apparaît et vous pouvez le corriger. Les PDF scannés et les photos sont reconnus
   automatiquement. Relisez-les rapidement, car la reconnaissance peut faire quelques erreurs.
3. Choisissez le mode :
   - **Narrateur** : tout le texte est lu par la voix choisie.
   - **Dialogue** : Lis-moi repère les personnages et vous choisissez une voix pour chacun.
     Le récit autour des répliques est lu par la voix de la narration.
4. Cliquez sur **Lire**. La phrase lue est surlignée en jaune.
   **Pause**, **Reprendre** et **Arrêter** contrôlent la lecture. Le curseur **Vitesse** va de 0,7× à 1,5×.
5. **Enregistrer l'audio…** crée un fichier **M4A** (compact, pour l'iPhone ou l'app Musique) ou
   **WAV** avec tout le texte.

Le bouton **Écouter** à côté de chaque voix fait entendre un court extrait.

### Dialogues reconnus

| Écriture | Exemple |
|---|---|
| Nom suivi de deux-points | `Marie : Bonjour !` |
| Tiret en début de ligne (les personnages alternent) | `— Tu viens ?` / `— Oui !` |
| Guillemets | `« J'arrive », dit-elle.` |

Les incises comme « dit-il » ou « s'exclama Marie » sont lues par la voix de la narration.

### Voix incluses

| Voix | Type |
|---|---|
| Siwis | femme, très naturelle (Kokoro) |
| Tom | homme (Piper) |
| Pierre | homme (Piper) |
| Jessica | femme (Piper) |

---

<a id="english"></a>

## English

Lis-moi ("read to me") is a macOS app that reads French text aloud with natural voices,
**fully offline**. It reads with one narrator voice, or gives each character in a dialogue a
voice of its own.

- Opens PDF (text layer, and OCR for scanned pages), images (OCR), .docx, .rtf, .txt and .md
  files, or pasted text.
- Cleans text from PDFs: hyphenated line breaks, wrapped lines, page numbers, running headers,
  spaces and quotes.
- Detects French dialogue conventions: `Nom : texte`, lines starting with a dash (—, – or -),
  and « guillemets ». Speech tags ("dit-il") go to the narrator.
- Reads sentence by sentence in the background, so audio starts quickly and long documents work.
  The sentence being read is highlighted.
- Play, pause/resume and stop controls, a 0.7×–1.5× speed slider, and a preview for each voice.
- Exports the whole text to WAV or M4A.

### Installing (for the person you send it to)

Open `Lis-moi.dmg` and drag **Lis-moi** onto **Applications**. The app is not notarized, so the
first launch is blocked. Click **Done**/**OK** in the message, then open **System Settings →
Privacy & Security**, scroll to **Security**, click **Open Anyway** next to "Lis-moi was
blocked…", and confirm. This is only needed once.

### Building

Requirements: a Mac with Apple Silicon (arm64), macOS 13 or later, Xcode Command Line Tools, and
[uv](https://docs.astral.sh/uv/). Homebrew is not needed, and the system Python is never used.

```sh
./scripts/build.sh            # uv sync → download models → tests → PyInstaller → codesign → dmg
SKIP_TESTS=1 ./scripts/build.sh
```

This produces `dist/Lis-moi.app` (about 480 MB) and `dist/Lis-moi.dmg` (about 305 MB). The app
contains Python, Qt, ONNX Runtime, espeak-ng and the voice models. It does not need anything
installed on the target Mac, and it never connects to the internet.

Development:

```sh
uv python install 3.12
uv sync
uv run python scripts/download_models.py   # into models/ (gitignored)
uv run pytest                              # 49 tests
uv run python -m lis_moi                   # run the app
```

To check a built app end to end without the GUI (all samples, every voice, WAV and M4A export):

```sh
dist/Lis-moi.app/Contents/MacOS/Lis-moi --selftest samples /tmp/lismoi-out
```

### Project layout

| Path | What it does |
|---|---|
| `src/lis_moi/extract.py`, `ocr.py` | File reading; PDF via pypdfium2; OCR via Apple Vision (fr-FR + en-US, accurate mode) |
| `src/lis_moi/cleaning.py` | French text cleaning |
| `src/lis_moi/dialogue.py` | Sentence splitting and dialogue/speaker detection, with character offsets for highlighting |
| `src/lis_moi/tts.py`, `voices.json` | Voice registry: Kokoro (`ff_siwis`) and Piper voices, all resampled to 24 kHz |
| `src/lis_moi/pipeline.py`, `audio.py`, `player.py` | Utterances and pauses, WAV/M4A rendering (`afconvert`), streaming playback |
| `src/lis_moi/app.py` | PySide6 user interface |
| `scripts/` | `build.sh`, `download_models.py`, `make_icon.py`, `make_samples.py` |
| `samples/` | Sample French dialogue, a PDF with one scanned page, an image |

### Adding a voice

Add an entry to `src/lis_moi/voices.json` with `"engine": "piper"` and a model name from
[rhasspy/piper-voices → fr/fr_FR](https://huggingface.co/rhasspy/piper-voices/tree/main/fr/fr_FR)
(e.g. `fr_FR-gilles-low`, or `fr_FR-mls-medium` with a `"speaker"`). Then run
`scripts/download_models.py` and rebuild.

### Licence

GPL-3.0 (see [LICENSE](LICENSE)), because piper-tts and espeak-ng are GPL-3.0. Voice and library
licences are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
