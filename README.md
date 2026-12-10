# Lis-moi

**Français** · [English](#english)

Lis-moi est une application pour Mac qui lit à voix haute des textes en français, avec des voix
naturelles. Elle fonctionne entièrement **hors connexion** : rien n'est envoyé sur Internet.

Elle lit un texte avec une seule voix (mode **Narrateur**), ou attribue une voix différente à
chaque personnage d'un dialogue (mode **Dialogue**).

![Lis-moi lit un dialogue : la phrase en cours est surlignée en jaune](docs/screenshot.png)

## Utilisation

### Installer

Lis-moi fonctionne sur un Mac avec puce Apple (M1 ou plus récent) et **macOS 26 (Tahoe) ou plus
récent**. Il n'y a rien d'autre à installer : ni Xcode, ni Python, ni connexion Internet.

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

1. **Glissez un fichier ou une photo** dans la fenêtre (en haut ou directement dans la zone de texte), ou cliquez sur **Ouvrir un fichier**. Une image glissée depuis Photos, Aperçu ou une page web fonctionne aussi.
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
5. **Enregistrer l'audio** crée un fichier **M4A** (compact, pour l'iPhone ou l'app Musique) ou
   **WAV** avec tout le texte.

Le bouton **Écouter** à côté de chaque voix fait entendre un court extrait.

### Mise en forme IA des dialogues

Un texte venu d'une photo, d'un PDF ou d'un livre mélange souvent récit et répliques, avec des
noms abîmés par la reconnaissance, des numéros de page et des lignes coupées. Quand **✨ Mise en
forme IA** est cochée (c'est le réglage par défaut), Lis-moi en fait juste après l'ouverture,
**sur votre Mac, sans Internet**, un dialogue clair, une réplique par ligne :

```
Chez le médecin

Médecin : Bonjour Monsieur, en quoi puis-je vous aider ?
Monsieur : Bonjour, je ne sais pas ce que j'ai. J'ai très mal au ventre.
```

**Si le texte donne déjà les noms**, Lis-moi les reprend tels quels, sans IA et sans rien
inventer. Il reconnaît aussi les noms abîmés : `Médecin Q Bonjour…`, `Médecin * D'accord…`,
`Médecin® …` (l'icône d'une capture d'écran lue comme une lettre ou un symbole), un nom seul sur
sa ligne avec la réplique en dessous, ou `MARIE. — …`. Chacun devient `Médecin : …`, et les
lignes coupées d'une même réplique sont réunies.

**Si le texte ne donne aucun nom** (tirets, guillemets, ou un seul paragraphe sans aucune marque),
l'IA devine où chaque réplique commence et qui parle. Elle utilise un nom quand le texte le montre
clairement (« répondit Thomas » ; « Bonjour, madame Girard ! » est dit *à* Mme Girard), sinon
**Personne 1**, **Personne 2**…

Dans les deux cas :

- le récit et les incises (« dit-il ») restent des lignes sans nom, lues par la voix de la narration ;
- numéros de page, symboles parasites, lettres mal reconnues dans les mots (« viIle ») et lignes
  coupées sont nettoyés ;
- **les mots ne changent pas** : l'IA ne réécrit rien, elle indique seulement qui parle. Les fautes
  d'orthographe du texte restent donc telles quelles.

Une fenêtre **Vérifier la mise en forme** montre l'avant et l'après (vert : ajouté, rouge :
retiré). Le texte de droite peut être retouché (par exemple remplacer « Personne 1 » par un nom).
**Accepter** le met dans la zone de texte, choisit le mode **Dialogue** et donne une voix à chaque
personnage ; **Garder l'original** ne change rien. Après avoir accepté, ⌘Z revient au texte
d'origine. **Mettre en dialogue** relance la mise en forme sur le texte affiché.

Les petites images (captures d'écran de téléphone) sont agrandies avant la reconnaissance du
texte, pour ne pas perdre de lignes.

Le moteur se choisit dans la liste sous la case à cocher :

| Choix | Ce qu'il fait |
|---|---|
| **Auto** | Le modèle intégré, avec Apple Intelligence en secours ; Apple Intelligence seule si le modèle intégré ne peut pas démarrer |
| **Apple** | Apple Intelligence (macOS 26 ou plus récent, Apple Intelligence activée dans les Réglages) |
| **Modèle intégré** | Ministral 3 3B, inclus dans l'application (fonctionne sur tout Mac Apple Silicon) |
| **Désactivé** | Seulement le nettoyage simple |

Auto commence par le modèle intégré parce qu'il repère mieux les personnes que le modèle d'Apple
sur nos exemples (voir le tableau plus bas). Le moteur ne sert que pour les textes sans noms. La ligne « Actif : … » indique le moteur utilisé et,
le cas échéant, pourquoi un autre n'est pas disponible.

**Au démarrage**, Lis-moi vérifie que la mise en forme IA a tout ce qu'il lui faut. Si quelque chose
manque (Apple Intelligence désactivée ou en cours de téléchargement, modèle intégré abîmé ou
mémoire insuffisante), une fenêtre explique le problème et comment le régler. Le bouton **Ouvrir
les Réglages** ouvre directement la bonne page des Réglages Système. Lis-moi continue de fonctionner
en attendant : avec le modèle intégré, ou avec un simple nettoyage du texte. Cochez **Ne plus
afficher ce message** pour ne plus voir cet avertissement (un autre problème sera quand même signalé).

### Dialogues reconnus

| Écriture | Exemple |
|---|---|
| Nom suivi de deux-points | `Marie : Bonjour !` |
| Tiret en début de ligne (les personnages alternent) | `— Tu viens ?` / `— Oui !` |
| Guillemets | `« J'arrive », dit-elle.` |
| Ligne sans nom (récit) | `Il ferma la porte.` |
| Personne sans nom | `Personne 1 : Tu viens ?` |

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
- Optional on-device AI dialogue formatting (see below).

### AI dialogue formatting

After a file is opened or text is pasted, Lis-moi can turn it into a clean script, one turn per
line, in the `Speaker : text` format the dialogue parser reads. Narration and speech tags stay as
plain lines (the parser gives them to the narrator voice). Page numbers, stray symbols, OCR letter
swaps inside words and broken lines are removed. Everything runs locally. The words themselves are
never rewritten, summarized or corrected.

- **Texts that name their speakers: no AI.** `correction/script.py` finds speaker labels written
  in the text, including the ones OCR damages: a name followed by an icon read as `Q`, `*`, `•`,
  `®`, `1`, commas…, a name alone on its line with the reply below, `MARIE. —`, `Paul :`, or a
  known name directly followed by the reply. A name must label two turns, or two different names
  must have a clear separator or icon, so prose ("Marie, Paul et Léa partirent.") is never taken
  for a script. Each turn becomes `Name : text` with its broken lines joined; names are never
  invented. A word check compares the script with the lines kept.
- **Texts that don't: the model labels pieces.** `correction/units.py` cuts the cleaned text into
  numbered pieces (sentences, speech tags cut out of replies, whole lines when the text is laid
  out one turn per line) and gathers clues: dialogue dash, « », speech tag, third-person past tense
  (narration), *tu/vous*, imperatives and vocatives (speech), people named in the text. The engine
  answers only `{"labels":[{"n":…,"speaker":…}]}` under a JSON schema at temperature 0.
  `corrector.py` then applies fixed rules over the labels: tags and past-tense narration are
  narration, a tag that names someone ("répondit Thomas") settles who spoke, nobody answers their
  own question, a reply that calls someone by name is said *to* them (this also sets right an
  engine that labels each reply with the person spoken to), a label that slipped onto the
  narration before a reply moves to the reply, and each new dash is a new speaker. Speaker names
  must be people named in the text (`Léa`, `Girard` → `Madame Girard`, not `L'odeur`); others
  become `Personne N`. `render.py` writes the lines with the original words; a check at the start
  makes sure every source word is in a piece.
- **OCR.** Images under 1,200 px are enlarged (up to 4×) before Vision reads them: a 236 × 347
  phone screenshot otherwise loses whole lines. A short box at the left of the page (a name
  column) is put in front of the text box on the same row.
- **Engines.** *Auto* (default) uses the bundled **Ministral 3 3B Instruct 2512** (Q3_K_S GGUF,
  1.6 GB, Apache-2.0) through llama-cpp-python with Metal, with Apple Intelligence (through
  [apple-fm-sdk](https://pypi.org/project/apple-fm-sdk/), macOS 26+) as backup for a chunk the
  model fails. Each chunk of about 1,100 characters gets two tries on the main engine (the second
  insists on labelling every piece), then the backup, then the fixed rules alone. The user can
  force *Apple*, *Modèle intégré* or *Désactivé*.
- **In the app.** A *Vérifier la mise en forme* window shows before and after with a word diff
  (green added, red removed), the speakers found, whether the AI was used, any passage it could
  not label and what was removed. The after side is editable. *Accepter* puts it in the page as
  one undoable edit, switches to *Dialogue* mode and gives each speaker a voice; *Garder
  l'original* changes nothing.
- **Start-up check.** At launch, a background check (`correction/health.py`) loads the bundled
  model and asks Apple's model whether it is available. Each problem (Apple Intelligence off,
  model still downloading, Mac not eligible, bundled model missing, damaged or out of memory)
  gets a French explanation, the fix, what Lis-moi does meanwhile and, where there is one, an
  *Ouvrir les Réglages* button for the right System Settings pane. In Auto, a problem with the
  backup alone is not shown. *Ne plus afficher ce message* hides that problem for good; a
  different problem still shows. A file opened during the check is formatted as soon as it ends.

Evaluation on the 11 messy samples in `samples/noisy/` against hand-written scripts in
`samples/noisy/expected/` (per-sample results and metric definitions in
[docs/correction-eval.md](docs/correction-eval.md)):

| Engine | Turns found | Right person | Right name | Words changed (CER) | Time (11 samples) |
|---|---|---|---|---|---|
| Before (simple cleaning, no formatting) | 34/86 | 16/58 | 4/43 | 0.063 | 0 s |
| Ministral 3 3B Q3_K_S (bundled, Auto) | 78/86 | 52/58 | 38/43 | 0.001 | 20 s |
| Apple Intelligence | 67/86 | 36/58 | 24/43 | 0.001 | 21 s |

The three samples that name their speakers (theatre, interview, chat screenshot) are formatted
without AI and score the same with both engines. The remaining word errors are OCR misreads in
the screenshot ("joumée"), which are not corrected. The weakest case is a single paragraph with
no marks at all (the held-out `marche.txt`: 5 of 9 turns). With an earlier revision of the rules,
Ministral Q4_K_M did a little better than Q3_K_S but makes the dmg larger than 2 GB, and Qwen3.5
2B and Luth 2B did worse. Re-run with:

```sh
uv run python scripts/eval_correction.py --engines rules bundled apple path/to/other.gguf
```

### Installing (for the person you send it to)

Lis-moi needs an Apple Silicon Mac with macOS 26 (Tahoe) or later. Open `Lis-moi.dmg` and drag
**Lis-moi** onto **Applications**. The app is not notarized, so the
first launch is blocked. Click **Done**/**OK** in the message, then open **System Settings →
Privacy & Security**, scroll to **Security**, click **Open Anyway** next to "Lis-moi was
blocked…", and confirm. This is only needed once.

### Building

Requirements to build: a Mac with Apple Silicon (arm64), Xcode with the macOS 26 SDK or later
(apple-fm-sdk is compiled with Swift), and [uv](https://docs.astral.sh/uv/).

The app runs on **macOS 26.0 or later**, even when built on a newer macOS. Every compiled part
targets 26.0: llama-cpp-python through `MACOSX_DEPLOYMENT_TARGET`/`CMAKE_OSX_DEPLOYMENT_TARGET`,
and apple-fm-sdk through its Swift package (`.macOS(.v26)`; the few newer APIs it wraps are behind
`#available` checks, weak-linked or back-deployed, and Lis-moi doesn't use them). `build.sh` fails
if any binary in the app needs a newer macOS:

```sh
uv run python scripts/check_macos_target.py dist/Lis-moi.app --max 26.0
```

The target Mac needs neither Xcode nor the Command Line Tools: the app links only system
libraries (FoundationModels, the Swift runtime in `/usr/lib/swift`, Metal) and what it bundles. Homebrew is not needed, and the system Python is never used.

```sh
./scripts/build.sh            # uv sync → download models → tests → PyInstaller → codesign → dmg
SKIP_TESTS=1 ./scripts/build.sh
```

This produces `dist/Lis-moi.app` (about 2.0 GB) and `dist/Lis-moi.dmg` (about 1.92 GB, LZMA
compressed, under GitHub's 2 GB release limit). The app contains Python, Qt, ONNX Runtime,
espeak-ng, llama.cpp, the voice models and the 1.6 GB correction model.

`llama-cpp-python` is compiled from source with Metal. `build.sh` sets the flags for you; to sync
by hand, export the same variables first:

```sh
export MACOSX_DEPLOYMENT_TARGET=26.0
export CMAKE_ARGS="-DGGML_METAL=on -DGGML_METAL_EMBED_LIBRARY=on -DGGML_NATIVE=off \
  -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod+fp16 -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=26.0 -DLLAMA_BUILD_TESTS=off -DLLAMA_BUILD_EXAMPLES=off"
uv sync --reinstall-package llama-cpp-python --no-cache   # uv would reuse an older build
``` It does not need anything
installed on the target Mac, and it never connects to the internet.

Development:

```sh
uv python install 3.12
uv sync
uv run python scripts/download_models.py   # into models/ (gitignored)
uv run pytest                              # 96 tests
uv run python -m lis_moi                   # run the app
```

To check a built app end to end without the GUI (all samples, every voice, WAV and M4A export,
each correction engine and the start-up check):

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
| `src/lis_moi/correction/` | Dialogue formatting: named speakers without AI (`script.py`), cutting into pieces and cleanup (`units.py`), engines (Apple, llama.cpp), prompt and schema, label rules (`corrector.py`), script rendering, start-up check |
| `src/lis_moi/app.py`, `correction_ui.py` | PySide6 user interface, formatting settings, before/after review window and start-up notice |
| `scripts/` | `build.sh`, `check_macos_target.py`, `download_models.py`, `eval_correction.py`, `make_icon.py`, `make_samples.py`, `make_noisy_samples.py` |
| `samples/` | Sample French dialogue, a PDF with one scanned page, an image; `noisy/` holds messy inputs with the expected scripts |

### Adding a voice

Add an entry to `src/lis_moi/voices.json` with `"engine": "piper"` and a model name from
[rhasspy/piper-voices → fr/fr_FR](https://huggingface.co/rhasspy/piper-voices/tree/main/fr/fr_FR)
(e.g. `fr_FR-gilles-low`, or `fr_FR-mls-medium` with a `"speaker"`). Then run
`scripts/download_models.py` and rebuild.

### Changing the correction model

The bundled model is the `"corrector"` entry in `voices.json` (file name, pinned download URL,
licence). Any instruct GGUF that llama.cpp supports can go there; compare it first with
`scripts/eval_correction.py --engines rules bundled path/to/new.gguf`. Keep the dmg under 2 GB:
the rest of the app takes about 300 MB.

### Licence

GPL-3.0 (see [LICENSE](LICENSE)), because piper-tts and espeak-ng are GPL-3.0. Voice and library
licences are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
