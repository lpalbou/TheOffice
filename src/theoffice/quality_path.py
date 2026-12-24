import re
"""The quality path: the semi-deterministic road a new room follows from the brief to the product.

Why (room review of 2026-12-20): a Full room built a complete shooter in five hours and its customer found the art
schematic, the play slow and empty and the sound poor; the design had never been judged for the customer, nobody had
looked at what the best games of the kind do, the first round went wide instead of deep, the checks measured counts and
never a user's experience. The owner's own path: a state of the art and a tool inventory first; a proposal of
architecture and design that both the manager (feasible, plannable) and the customer's delegate (what the customer
wants) accept; then the board, filled by the manager and revised as the work teaches; each role protecting its own
responsibility. The best-known practices add to it: a bar to beat written down before anything is designed (working
backwards), alternatives considered in the proposal (design docs), the biggest risk retired first with a probe (spikes,
elaboration), a premortem at the gate, a walking skeleton then a vertical slice before breadth (game milestones), a
definition of done per item, a QA that judges as a developer and as a user (bug bash, usability), and a customer's
delegate who judges the proposal, not only the builds.

The path is on in rooms created with project['path'] == 'quality' (the API's default for new rooms). Rooms from before
keep the road they started on; the tests of that road are unchanged."""

PATH = 'quality'

SOTA_PATH = 'docs/state-of-the-art.md'
TOOLS_PATH = 'docs/tools.md'
REFERENCES_PATH = 'docs/design-references.md'

# ---- Discovery: three documents written in parallel before the architecture and the design are proposed ----------
DISCOVERY = (
    dict(key='sota', owner='Mara', path=SOTA_PATH, title='State of the art: {title}',
         context=('DISCOVERY, before anything is proposed: the state of the art. Find what exists for what this customer asks (research tools: web_search, skim_url, fetch_url; '
                  'your own knowledge when the net is off), and write {path}:\n'
                  '1. The comparison set: three to six existing products, methods or papers of this kind, in the customer\'s own world (the kind they named, the references they gave), '
                  'each in two lines: what it is, what it does best.\n'
                  '2. THE BAR TO BEAT: what the best of them do, as measurable qualities this product must match or beat (counts, times, sizes, depth: "about twenty things on screen at the '
                  'busiest moment, four layers in motion", "a whole game in 90 minutes", "an answer right on the published benchmark within 2 percent"). Ten lines at most, each checkable.\n'
                  '3. What they get wrong that this product can do better, from the customer\'s words.\n'
                  '4. The three biggest technical risks of building to that bar here (offline, in the browser, with the tools in this room), each with the probe that would retire it.\n'
                  'Short, concrete, sourced (a URL or a title per claim). Report ready when the file renders.'),
         criteria=['{path} exists and renders', 'A comparison set of three to six existing products, methods or papers of the kind the customer asked for, each with what it does best',
                   'A bar to beat of at most ten measurable qualities the product must match or beat', 'The three biggest technical risks, each with the probe that would retire it']),
    dict(key='tools', owner='Linus', path=TOOLS_PATH, outputs=(TOOLS_PATH, 'probes'), title='Tools and probes: {title}',
         context=('DISCOVERY, before anything is proposed: the tools. Inventory what the team could leverage to build this product under its constraints (what runs here: the browser from '
                  'index.html with no network, or the runtime the brief names; licences; size; maturity), and write {path}:\n'
                  '1. Candidate libraries, engines, formats and techniques, one table: name, what it would do for us, licence, how it is obtained offline (vendored file, written by us), '
                  'fit (use / maybe / no) and why.\n'
                  '2. PROBES: for each candidate marked use or maybe, and for the riskiest assumption of the product (its hardest rendering, computation, audio or data), one executable probe '
                  'you ran in this room (a small page or script under probes/), with what happened: numbers (frames per second with N objects, time for the computation, bytes). '
                  'A candidate you could not probe is "no" for now.\n'
                  '3. The recommended stack in five lines, and the one assumption that still needs the architecture to decide.\n'
                  'Report ready when the file renders and the probes are in the workspace.{art}'),
         criteria=['{path} exists and renders', 'A table of candidate tools with licence, offline availability and a use / maybe / no verdict',
                   'An executable probe under probes/ for each candidate kept and for the riskiest assumption, with the numbers it gave', 'A recommended stack in five lines']),
    dict(key='design', owner='Ada', path=REFERENCES_PATH, title='Design references: {title}',
         context=('DISCOVERY, before anything is proposed: the references. Look at what the customer gave (their pictures and links are in the dossier; open each with read_file) and at the '
                  'best products of this kind, and write {path}:\n'
                  '1. For each customer picture: what gives it its quality, in measurable terms (how many things on screen, how many layers, shading, motion, type, density, palette).\n'
                  '2. Three to five references of the kind (named, with a URL or title): the conventions a user of this kind expects (screens, controls, feedback, pacing, sound), '
                  'and the quality markers that separate the best from the rest.\n'
                  '3. THE DESIGN BAR: ten lines at most, each a checkable quality the design and then the product must show (per screen or moment: objects, layers, motion, feedback, '
                  'sound), derived from 1 and 2 and from the customer\'s words.\n'
                  'Report ready when the file renders.'),
         criteria=['{path} exists and renders', 'Each customer picture analysed in measurable terms', 'Three to five named references with their conventions and quality markers',
                   'A design bar of at most ten checkable qualities']),
)
DISCOVERY_STARTED = ('Discovery first: Mara writes the state of the art and the bar to beat ({sota}), Linus the tool inventory with executable probes ({tools}), Ada the design references '
                     'and the design bar ({refs}), all three at once. The architecture and the first design are proposed from them.')

# What Theo's kickoff adds on this path.
KICKOFF_ADD = ('THE QUALITY PATH. The office has assigned the discovery: #{sota} (Mara, {sota_path}), #{tools} (Linus, {tools_path}), #{refs} (Ada, {refs_path}). '
               'Give the architecture task and the design task dependencies=[{sota}, {tools}, {refs}] and name the three files in their input_paths: the proposal is written from the '
               'state of the art, the tools probed and the design bar, not from the brief alone. The office adds these dependencies if you leave them out.\n\n')

# What the proposal must contain beyond the architecture's own criteria.
ARCHITECTURE_ADD = ('THE PROPOSAL (quality path). Read '+SOTA_PATH+', '+TOOLS_PATH+' and '+REFERENCES_PATH+' first; the architecture is written from them. Beyond its diagrams and '
                    'contracts the document states: GOALS AND NON-GOALS (what this product will not do, and why); ALTERNATIVES: two ways of building it with their trade-offs and the one '
                    'chosen, with reasons from the tools probed; THE BAR: how the architecture reaches each line of the bar to beat (or says which line it gives up and why); '
                    'ACCEPTANCE EXAMPLES: for each of the one or two flows that carry the product, three concrete examples in the form given / when / then, with values, that become '
                    'the first tests (written in the document as given / when / then with values, not as files: Linus writes the tests and the examples of each kind in the base; an architecture task '
                    'that writes probe files for every kind runs out of its turns, as two rooms did); DEFINITION OF DONE for a unit of content in this product (what every item must have before it is reported ready: its known-answer check, its look '
                    'and sound inspected, its place in the default run); and THE RISK RETIRED FIRST: which of the three risks of the state of the art the walking skeleton proves, how.')
DESIGN_ADD = ('THE PROPOSAL (quality path). Read '+REFERENCES_PATH+' and '+SOTA_PATH+' first: the design shows the product at the design bar written there, and the presentation page '
              'quotes each line of that bar beside the frame that meets it. The team builds what the design shows and rarely more.')
PREMORTEM = ('PREMORTEM, one line at the end of your answer: it is three rounds later and the customer found the product mediocre; the most likely reason, from this document, '
             'and the change that would prevent it.')

# What the customer's delegate reads when she judges the proposal, not the drawing alone.
PROPOSAL_LOOK = ('THE PROPOSAL. The team proposes an architecture and a design for the customer; both must be right before anything is built, and you judge them for the customer. '
                 'Read '+SOTA_PATH+' (the comparison set and the bar to beat Mara found) and the first part of docs/architecture.md (goals and non-goals, alternatives, how it '
                 'reaches the bar, the acceptance examples) with read_file, then the design below. Judge three things, in observed: (1) is the comparison set the customer\'s world, '
                 'and is the bar at least as good as what exists for them; (2) would a product built exactly as architected and drawn earn the customer\'s own words and beat that bar, '
                 'or merely meet the brief; (3) what the proposal gives up (non-goals) that the customer would miss. A change may be about the design or about the proposal\'s substance: '
                 'say which, and begin it with "Design:" or "Proposal:". You judge as the customer\'s delegate, from their seat; you do not design.\n')

# The sign-off: feasibility, the roadmap and the premortem.
SIGNOFF_ADD = ('THE QUALITY PATH: three things before the first tasks. (a) FEASIBLE: say in one line whether the proposal is buildable here with the tools probed ('+TOOLS_PATH+') '
               'at the bar written ('+SOTA_PATH+'), and if not, revise the architecture task with revise_task and end: the team reviews it again. (b) THE ROADMAP: with update_dashboard '
               'record roadmap=[...]: the milestones in order, each {{"milestone": its name, "exit": what must be true to pass it, as the customer and Riley can see it, '
               '"items": the work planned under it, titles only}}. The milestones of this path are: walking skeleton (the base: one real journey end to end), vertical slice (ONE part of '
               'the product at the quality the whole must have: its first stage, screen or scenario complete with its look, sound and feel, judged against the bar), alpha (everything '
               'the brief names is present), beta (complete, tuned and polished), release. Plan under them every item the product needs, from the brief, the bar and the design bar: '
               'this is the board as the customer sees it; rounds are planned from it and it is revised after every check. (c) PREMORTEM: one decision on the dashboard: the most likely '
               'way this product ends mediocre, and what the roadmap does about it. Then create the base task.')
DISCOVERY_WAIT = 2400           # seconds after the kickoff before a discovery document that has not come lets the proposal go on without it
DISCOVERY_RESUMED = 'The discovery document #{id} stopped ({why}): the office takes it up once more; the proposal waits for it.'
DISCOVERY_DROPPED = 'The discovery document #{id} is not coming ({why}): the proposal goes on without it; what it would have said is a known gap of this room.'
ROADMAP_MISSING = 'The sign-off recorded no roadmap: Theo\'s next board review writes it with update_dashboard before the first round is planned.'
ROADMAP_FIRST = ('This room follows the quality path and its dashboard has no roadmap yet. Before planning a round, record it with update_dashboard(roadmap=[...]): the milestones '
                 '(walking skeleton, vertical slice, alpha, beta, release) with their exit criteria and the items planned under each. Then call plan_items again.')
ROADMAP_ROW = dict(type='object', properties=dict(milestone={'type': 'string'}, exit={'type': 'string'}, items={'type': 'array', 'items': {'type': 'string'}}), required=['milestone', 'exit'])
MILESTONES = ('walking skeleton', 'vertical slice', 'alpha', 'beta', 'release')

# What Theo's plan of a round reads on this path.
PLAN_ROADMAP = ('THE ROADMAP (quality path):\n{lines}\n'
                'Plan this round from the roadmap: the items of the milestone the product is at, in its order, and revise the roadmap with update_dashboard when the check or the '
                'customer\'s delegate taught something (an item added, dropped or moved is a decision: say why).\n')
PLAN_SLICE = ('ROUND 1 IS THE VERTICAL SLICE. The base is a walking skeleton. Before breadth, bring ONE part of the product to the quality the whole must have: the first stage, '
              'screen or scenario, complete with its look (at the design bar of '+REFERENCES_PATH+'), its sound, its pacing and its feedback, so that the customer\'s delegate '
              'can judge the bar on something real. Plan the slice as items on that one part; no second stage, world or scenario in this round. Breadth comes once she finds the slice on course.\n')
SLICE_REFUSED = ('Only repairs were accepted: the {n} items that would have made the slice were refused: {why}. Correct them and send the whole plan again in one call, repairs included. ')
SLICE_NOT_A_REPAIR = ('ROUND 1 IS THE VERTICAL SLICE: a round of repairs alone spends one of the {rounds} rounds on nothing the customer sees. Plan the slice\'s content items in this '
                      'call (the first stage or scene with its pictures, play and sound at the full quality) with the repair among them as a core item.')
PLAN_NO_ROADMAP = 'THE ROADMAP (quality path): none recorded yet. Record it with update_dashboard before planning.\n'

# Riley's two perspectives in the check of the whole build.
CHECK_ADD = ('THIS ROOM FOLLOWS THE QUALITY PATH: you check as an engineer and as a user, and report both.\n'
             'AS A USER: before any switch or scenario, use the product as a first-time user would for at least five distinct moments of real use on the ordinary path (open it, learn '
             'it, do the main thing, meet its difficulty, reach a later moment), and report them in `user`: {{"moment": when, "saw": what happened, "felt": what a user feels there '
             '(lost, bored, rushed, delighted, cheated), "severity": "high" when a user would stop, "medium" when they would grumble, "low" otherwise}}. At least five rows; a row with '
             'severity high or medium is work for the team. Pace, density, difficulty, clarity and reward are what you judge here, not the lines. One row is the pace measured: the longest stretch '
             'in the first two minutes of ordinary play (or use) with nothing to meet, do or decide, in seconds, and how many distinct things were on screen at the busiest moment; a stretch over '
             'five seconds in a game is severity high, and the team\'s item for it carries the number to beat.\n'
             'AS AN ENGINEER: report in `engineering` at least three rows {{"aspect": "tests" or "errors" or "performance" or "code" or "size" or "sound", "measured": the numbers (tests found '
             'and their result, console errors in a session, frame times or run time under load, file sizes and duplication, the self-check), "verdict": "sound" or "weak" or "broken"}}. '
             'When the brief asks for music or effects, one row is "sound", measured with browser_test\'s listen step at three moments (the first screen, the main thing in use, a later moment): '
             'contexts, rms_mean, silent_share, events and the fingerprint of each; silence where music is asked, or one fingerprint for stages that must differ, is a failing line, not "not observed" (except at the base: a skeleton has no sound yet, and its silence is thin).\n')
# The README is the product's first words to its user. Two delivered rooms (Aurora · art, Lunar · art 2, 21 December) went out with a README that still called the product a slice or a
# walking skeleton in progress, against the charter: the check now reads it and records the defect itself, so a round fixes it before delivery.
STALE_README = re.compile(r'\b(walking skeleton|skeleton|vertical slice|slice|prototype|work in progress|in progress|not (?:yet )?in the base|not yet (?:done|built|implemented)|placeholder|specimen|fixture)\b', re.I)
README_DEFECT = dict(title='The README presents the product as unfinished work', where='README.md',
                     steps='Open README.md: its first lines say “{said}”. The README presents the product to its user (what it is, how to use it); the state of the work goes to the dashboard and the check, never into the README.', severity='medium')
STALE_README_ANYWHERE = re.compile(r'\b(walking skeleton|work in progress|vertical slice|not (?:yet )?in the base|not a (?:finished|complete|full) (?:game|product|release))\b', re.I)
def stale_readme(root):
    """The words of a README that present the product as unfinished work, or '': the full list in its first lines, the strongest phrases anywhere
    (Lunar · art 3 delivered with "This is a work in progress, not a fully balanced or verified commercial release" under a late heading)."""
    try: text = (root / 'README.md').read_text(encoding='utf-8', errors='replace')
    except OSError: return ''
    hit = STALE_README.search(text[:800]) or STALE_README_ANYWHERE.search(text)
    return hit.group(0) if hit else ''

CHECK_ROWS = {
    'user': dict(type='object', properties=dict(moment={'type': 'string'}, saw={'type': 'string'}, felt={'type': 'string'}, severity=dict(type='string', enum=['high', 'medium', 'low'])), required=['moment', 'saw', 'felt', 'severity']),
    'engineering': dict(type='object', properties=dict(aspect={'type': 'string'}, measured={'type': 'string'}, verdict=dict(type='string', enum=['sound', 'weak', 'broken'])), required=['aspect', 'measured', 'verdict']),
}
USER_ROWS = 5
ENGINEERING_ROWS = 3
CHECK_NO_USER = ('user needs at least {n} moments of first-time use on the ordinary path, each with what you saw, what a user feels there and a severity; this room follows the quality '
                 'path and the check judges the product as a user too.')
CHECK_NO_ENGINEERING = 'engineering needs at least {n} rows (tests, errors, performance, code, size) with the numbers measured and a verdict of sound, weak or broken.'

# What an item about looks asks of its builder on this path: a craft, with numbers Riley can count. Three focus rounds in a row drew "simple outlined polygons and
# repeated blocks" from the customer's delegate and "thin" from the checker: the builder had been told what to show, never how a drawn object gets its density.
ART_CRAFT = ('HOW A DRAWN OBJECT GETS ITS DENSITY (quality path). A flat outlined polygon reads as a placeholder whatever its size. Build every ship, enemy, boss and structure as a layered '
             'symbol: a silhouette with at least twelve distinct shapes for an enemy, thirty for a boss or a large structure; two shading bands and one highlight on every volume (a light side and '
             'a dark side, not one fill); inner detail lines (panels, vents, pipes, rivets, windows, lights); a glow, shadow or exhaust that ties it to the scene. Scenery is four parallax layers '
             'with different silhouettes and spacing, never one tile repeated. Render the scene at twice its size with render_file, set it beside the customer\'s reference picture, count the '
             'shapes and the layers, and only then report ready: the check counts them too.')

# ---- The art station (art_station.py): what changes when the room's endpoint has an image model ------------------
ART_STATION = ('THE ART STATION (quality path). Every picture in this product is an image made at the art station (make_image) or composed from them; a flat vector stand-in is a '
               'placeholder whatever its size. For this item: describe the ORIGINAL thing (its function, materials, palette, era, lighting, and the medium the design bar asks: 16-bit '
               'pixel art, photograph, ink); for a sprite sheet use transparent=true and slice=true; for pixel art pixel_size (256 for a sheet of small craft, 512 for a large machine) '
               'and colors (16 to 32); a background is separate plates, one per parallax layer (far, mid, near: shape=wide, the nearer ones transparent=true), never one painted frame, so the '
               'product can move them at different speeds; a sprite is made at the size the product draws it, and the hero object of a scene (the vehicle on its pad, the boss, the '
               'machine the player faces) is its own transparent plate that fills its picture, placed by the product at the scale the reference shows: a scene plate that holds it small '
               'cannot be enlarged afterwards; a boss or a large machine with moving parts is a sheet of its parts (body, arms, core, each an island), not one picture. Look at the result (it is attached to your next turn) beside the customer\'s reference with render_file: the '
               'same density and finish, or make it once more with what was missing named in the prompt; two tries per picture, then keep the better one. The item\'s file is the '
               'PNG; the atlas JSON lands beside it; tell in your report what Linus draws from it (frames by name, scale, the layer order).')
SOUND_STATION = ('THE SOUND STATION (quality path). Every sound in this product is a clip made at the sound station (make_sound): a theme per stage or scene from a mood (calm, tense, triumphant, '
                 'menacing, mysterious, playful, mournful, driving) with its own seed, key and tempo, or from a score; an effect per event (shot, hit, explosion, warning, pickup, boss_death, engine, '
                 'countdown, ui, success, failure, thrust, alarm) with its knobs; WAV files under assets/sound/ with their recipe beside them. An oscillator written in code is a placeholder. Two stages '
                 'that must sound different take different moods or scales, not the same recipe with another name: the result says when a clip is close to another, and the check\'s ear hears it. '
                 'The item\'s file is the WAV; tell in your report which event or scene plays it, looped or once, and at what level.')
LOAD_SOUND = ('THE SOUND STATION (quality path). The product\'s music and effects are the WAV clips under assets/sound/ (list_files; a JSON recipe beside each). Play them from the product\'s own '
              'folder with no network: a theme looped per stage or scene (an <audio loop> element or an AudioContext buffer), an effect per event, started at the first user gesture, with the '
              'music and effects volumes the brief asks; a sound that has no clip is asked of Ada (consult_specialist) and played when it exists, never synthesized in code. The check\'s ear '
              'measures what plays: a stage whose theme is not playing reads as silence, two stages on one clip read as one fingerprint.')
PLAN_SOUND = ('THE SOUND STATION IS OPEN: a thing the player hears (a stage\'s music, the effects of an event, a warning, an ending) is two items, Ada\'s clip item first (kind "music" or "effect", '
              'file assets/sound/<name>.wav) and the builder\'s item after it (after: her item\'s title) that plays it; a builder\'s item never writes an oscillator, and a round that leaves the brief\'s '
              'music to code is a round lost to a drone.\n')
SOUND_CHECK = ('THE SOUND: the clips under assets/sound/ carry their fingerprint (the JSON beside each). Listen (browser_test listen) at the title, in each stage or scene the brief names and at an event, '
               'and compare: a moment whose fingerprint matches no clip is code-made or silent; two stages on one fingerprint share one theme. Say which clips you heard where.\n')
DESIGN_SOUND = ('THE SOUND STATION. The proposal lets the delegate hear the direction: one theme sample (16 seconds) and two effects made with make_sound under design/, named in the presentation '
                'with the mood and the event each is for; the product\'s clips are the rounds\' items.')
MOTION_KIT = ('THE MOTION KIT (quality path). Animation is not written by hand: install_kit("motion") once puts the office\'s runtime at src/motion.js (sprites from the art station\'s atlases, tweens, '
              'parallax layers, particle presets, shake, flash, slow motion, and Sequence: plates in timed phases with pan, zoom, crossfade and overlays; its API comes back from install_kit). Call Motion.tick(dt) '
              'once a frame from the frame loop, and under __step from the step instead (never both), so the stepped check sees the same motion. A moment the brief wants animated (a launch, a boss, an explosion, a transition) is a Sequence of Ada\'s plates or a Sprite of her '
              'sheet with particles, never a scene that changes between two clicks; the check\'s eye (browser_test frames) measures what moved, and a still moment fails the line.')
MOTION_CHECK = ('THE MOTION: where the brief asks for animation, effects or a sequence (a launch, a boss, transitions), watch it with browser_test frames (3 to 5 seconds right after the moment starts) and '
                'report change_mean, change_max, drift and the regions that moved; a moment the eye reads as still (still: true, nothing moved or drifted anywhere) fails its line, whatever the log says; a small sprite that moves in place is motion.\n')
PLAN_MOTION = ('THE MOTION KIT IS OPEN: a moment the player watches (a launch, a landing, a boss entrance, a transition, an explosion) is Ada\'s plates or sheet first and a builder\'s item after it that '
               'plays them with the kit (a Sequence or a Sprite with particles), with the word motion in the item\'s title; a builder\'s item never describes motion as a log line.\n')
LOAD_ART = ('THE ART STATION (quality path). The product\'s pictures are the sheets and plates under assets/ (list_files; an atlas JSON beside each sliced sheet names its frames). '
            'Draw them with drawImage at an integer scale with imageSmoothingEnabled=false, never a vector stand-in for a thing that has a sheet; a thing that has none is asked of '
            'Ada (consult_specialist) and drawn when it exists, not invented in code; until her items fill assets/, the design\'s own pictures under design/ (list_files) are the product\'s, '
            'the base included: its sheets and plates, never its painted target frames (a whole scene with ship, enemies and shots in one picture is a composite to aim at, and drawn in '
            'the product it shows as tiled copies of a battle); a thing that exists only in a painted frame has no sheet yet. Load them once, before the first frame, from the product\'s own folder, with no network.')
DESIGN_ART = ('THE ART STATION (quality path). The proposal is made of real pictures, not drawings of pictures: before the presentation make at the art station (make_image, under '
              'design/) the hero sheet (the player\'s craft or figure and four distinct enemies or pieces, transparent, sliced), one plate per world or scene the roadmap names '
              '(shape=wide, with the layers the design bar asks), and the frame of the main screen; twelve pictures at most for the proposal. The presentation page shows each at '
              'product scale beside the line of the design bar it meets and names the customer\'s picture it answers (read_file shows you theirs; the page does not embed them). '
              'The customer\'s delegate judges these pictures as the customer would; a drawn placeholder is judged as missing.')
ART_CHARTER = (' Every picture in the product comes from the art station and was looked at beside the customer\'s reference before it was reported ready; nothing the product shows '
               'is a vector stand-in for a thing that could have a picture.')
ART_DISCOVERY = ('\nTHE ART STATION is open in this room: Ada makes PNG sheets and plates with an image model. Your inventory says how the product loads PNG sheets and atlas JSON '
                 'offline (one Image per sheet, drawImage at an integer scale, nearest-neighbour), with a probe page (probes/sheet.html) that draws a sheet it makes itself in an offscreen '
                 'canvas (a few coloured islands, an atlas object beside it) through drawImage at an integer scale, 200 sprites, and writes its frames per second in its page text; no '
                 'PNG file is needed for the probe (write_file writes text; the real sheets are Ada\'s).')
STATION_DISCOVERY = ('\nTHE OFFICE\'S OWN STATIONS, to inventory and to plan with: the SOUND STATION (Ada\'s make_sound: music loops from a mood or a score and effects from recipes, as WAV files '
                     'under assets/sound/ with their recipe and fingerprint; a product never synthesizes sound in code); the MOTION KIT (install_kit("motion") puts the office\'s runtime '
                     'at src/motion.js: sprites from atlases, tweens, parallax, particles, shake, flash, slow motion, sequences of plates; a product never hand-writes animation); and the '
                     'check\'s instruments in browser_test: listen (the ear: loudness, silence, a band fingerprint), frames (the eye: what moved, where), print (a page to PDF). Say in the '
                     'inventory how the product will play the clips and drive Motion.tick, and probe both (a page that plays a WAV it is given and animates one sprite with the kit).')
ART_LOOK = ('THE PICTURES. This room has an art station: the team makes real pictures (sheets, plates, scenes), so the medium of the customer\'s references is within reach, pixel '
            'art and photograph alike. Judge the pictures of the design as the customer would, beside their own: the same density, finish and scale of detail, or not; a drawn '
            'placeholder in the design is missing, not early.\n')
PLAN_ART = ('THE ART STATION IS OPEN: a thing the player sees (an enemy, a boss, a hazard, a pickup, a world\'s layers, a vehicle) is two items, Ada\'s picture first (its sheet or plate under assets/, '
            'kind "illustration" or the thing\'s kind, file assets/<name>.png) and the builder\'s behaviour item after it (after: her item\'s title), drawing that sheet; a builder\'s item never '
            'draws a thing in code, and an item of Linus\'s or Mara\'s for a visible thing without a picture item before it is a round lost to flat shapes.\n')
ART_CHECK = ('THE PICTURES: compare one frame of the product with the sheets under assets/ and the design\'s pictures under design/: the product draws them (at an integer scale, '
             'crisp), or it draws vector stand-ins; say which in `expert` (a row "Art comparison": works only when a picture file of the room is on screen, fails when the frame is '
             'shapes drawn in code, whatever their number) and in `user` (what a first-time user sees of the world).\n')

# ---- Role charters: what each role protects and enforces -------------------------------------------------------
CHARTERS = {
    'Theo': (' You protect the delivery and the appetite: the product the customer asked for, at the level they asked, in the rounds the level gives. You fill the board only from an agreed '
             'proposal and keep the roadmap true after every check; you decide go, recycle or cut at each milestone, and you never let a round go wide while the customer\'s delegate finds '
             'the last build off course.'),
    'Mara': (' You protect the bar to beat and the technical truth: the state of the art before the proposal, two alternatives before a choice, the biggest risk proven before it is '
             'built on, and every deviation from the agreed architecture written down with its reason.'),
    'Linus': (' You protect correctness at the source: tools probed before they are chosen, the walking skeleton first, tests with the code and the self-check green before anything '
              'is reported ready, and no silent change to the agreed design. The README presents the product to its user (what it is, how to use it); the state of the work, what is '
              'unverified or not yet done, goes to the dashboard and to the check, never into the README or onto the product\'s own screens as a disclaimer (no "specimen", "fixture" or "slice" '
              'label in a contents page or a title): a product that calls itself a fixture is read as one.'),
    'Ada': (' You protect the user\'s experience and the product\'s coherence: the references and the design bar before the design, the vertical slice as the quality reference for '
            'everything after it, and every visual and sound inspected against the bar before it is reported ready.'),
    'Riley': (' You check from two seats: as the engineer who reads the tests, the errors, the performance and the code, and as the first-time user who meets the product without a '
              'script and says where they are lost, bored, rushed or delighted. Acceptance examples that pass do not make a product usable; you say so when it is not.'),
}
DELEGATE_CHARTER = (' On the quality path you also judge the proposal before anything is built: the comparison set, the bar to beat, the architecture\'s goals and non-goals and the '
                    'design, strictly from the customer\'s seat: would they recognise it, would it beat what exists for them, what would they miss.')


def outputs(spec):
    """The files a discovery task may write: its document, and for the tools the probes folder (a first room's Linus was refused probes/platform.html)."""
    return list(spec.get('outputs') or (spec['path'],))


def repair_discovery(tasks):
    """A saved room's discovery tasks get the output paths their spec gives now (the tools task lacked probes)."""
    for t in tasks:
        spec = next((d for d in DISCOVERY if d['key'] == t.get('discovery')), None)
        if spec and t['state'] not in ('done', 'cancelled'):
            for p in outputs(spec):
                if p not in (t.get('output_paths') or []): t['output_paths'] = list(t.get('output_paths') or []) + [p]


def on(project):
    """Whether this room follows the quality path."""
    return bool(project) and project.get('path') == PATH


def discovery_ids(project):
    """The discovery tasks of the room: {'sota': id, 'tools': id, 'design': id}, or {}."""
    return dict((project or {}).get('discovery') or {})


def roadmap_rows(value):
    """The roadmap as Theo sends it, cleaned; raises ValueError when a row has no milestone or no exit."""
    if value is None: return None
    if not isinstance(value, list): raise ValueError('roadmap is a list of milestones: {"milestone": ..., "exit": ..., "items": [...]}.')
    rows = []
    for r in value:
        if not isinstance(r, dict): raise ValueError('Each roadmap entry is an object with milestone, exit and items.')
        name, exit_ = str(r.get('milestone') or '').strip(), str(r.get('exit') or '').strip()
        if not name or not exit_: raise ValueError('Each milestone of the roadmap has a name and an exit criterion the customer and Riley can see.')
        items = r.get('items') or []
        if not isinstance(items, list): raise ValueError('items of a milestone is a list of titles.')
        rows.append(dict(milestone=name[:80], exit=exit_[:400], items=[str(i).strip()[:120] for i in items if str(i).strip()][:60], **({'status': str(r['status'])[:20]} if r.get('status') else {})))
    if not rows: raise ValueError('The roadmap has at least one milestone.')
    return rows


def roadmap_lines(plan):
    """The roadmap of the dashboard as lines for a request, or ''."""
    rows = (plan or {}).get('roadmap') or []
    return '\n'.join(f'- {r["milestone"]}{" (" + r["status"] + ")" if r.get("status") else ""}: exit when {r["exit"]}' + (f'; items: {"; ".join(r["items"][:30])}' if r.get('items') else '') for r in rows)


def check_rows(user, engineering, need):
    """Riley's two perspectives, cleaned; with `need`, the rows are required (CHECK_NO_USER, CHECK_NO_ENGINEERING)."""
    said = lambda row, key: str((row or {}).get(key) or '').strip()
    users = [dict(moment=said(r, 'moment'), saw=said(r, 'saw'), felt=said(r, 'felt'), severity=said(r, 'severity').lower() if said(r, 'severity').lower() in ('high', 'medium', 'low') else 'low')
             for r in (user or []) if isinstance(r, dict) and (said(r, 'moment') or said(r, 'saw'))]
    engineers = [dict(aspect=said(r, 'aspect'), measured=said(r, 'measured'), verdict=said(r, 'verdict').lower() if said(r, 'verdict').lower() in ('sound', 'weak', 'broken') else 'weak')
                 for r in (engineering or []) if isinstance(r, dict) and said(r, 'aspect')]
    if need:
        if len([u for u in users if len(u['saw']) >= 10]) < USER_ROWS: raise ValueError(CHECK_NO_USER.format(n=USER_ROWS))
        if len([e for e in engineers if len(e['measured']) >= 5]) < ENGINEERING_ROWS: raise ValueError(CHECK_NO_ENGINEERING.format(n=ENGINEERING_ROWS))
    return users, engineers


def user_findings(report):
    """What a user would stumble on, from the check's user rows, as lines for the plan: severity high and medium."""
    return [f'- A first-time user would stop here ({u["severity"]}): {u["moment"][:80]}: {u["saw"][:160]}; they feel {u["felt"][:80]}' for u in (report or {}).get('user') or [] if u.get('severity') in ('high', 'medium')]
