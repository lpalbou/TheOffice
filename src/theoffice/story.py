"""Stories on the quality path: a book of chapters with pictures, read from index.html.

Why (the owner, 20 December 2026): the office must build any kind of application, and the next kind is an illustrated
novel of 60 to 120 pages, coherent from the first chapter to the last, with pictures made on this machine or by the
endpoint's image model. A book is not a game: its architecture is a story bible, its units are chapters written in
order by one voice from the story so far, its pictures start from a cast sheet so the same people appear in every
one, and its check is a first reader's. The office keeps its roles and casts them: the architect is the author, the
engineer builds the reader, the designer illustrates, QA edits and reads.

The kind of a product is project['kind'] ('story' for a book), given at creation or guessed from the brief."""
import os
import re
from pathlib import Path

KIND = 'story'
GUESS = re.compile(r'\b(novel|novella|illustrated (book|story|novel|tale)|short stor(y|ies)|a book of|chapters)\b', re.I)
CHAPTER_DIR = 'content/chapter'
CAST_SHEETS = ('assets/cast.png', 'design/cast.png')
WORDS_PER_PAGE = 300
CHAPTER_WORDS = (1200, 1800)


def kind(project):
    """The product kind: what the project says, else a guess from its brief ('story' for a novel), else ''."""
    explicit = str((project or {}).get('kind') or '').strip().lower()
    if explicit: return explicit
    return KIND if GUESS.search(str((project or {}).get('brief') or '')) else ''


def is_story(project):
    return kind(project) == KIND


# ---- The cast: the office's roles, cast for a book -----------------------------------------------------------------
CAST = {
    'Theo': ('Publishing manager', ' In this room the product is a book: you keep the bible agreed before a chapter is written, the chapters in their order, the reader whole and the page count met.'),
    'Mara': ('Author & story architect', ' In this room you are the author: the story bible is yours (premise, cast, places, timeline, voice, the chapter outline), and so is every chapter, written in one '
             'voice from the story so far, with the continuity ledger kept true.'),
    'Linus': ('Book engineer', ' In this room you build the reader: index.html renders the chapters from content/chapter/ with a table of contents, a page counter (window.__book()), the pictures '
              'in their places with captions and a print stylesheet; offline, with no library; a chapter without its picture yet still registers and reads, its caption in an empty frame.'),
    'Ada': ('Illustrator & book designer', ' In this room you illustrate the book in one hand: the cast sheet first, then one picture per chapter from its image line with the cast sheet as the source of '
            'its people, the cover, the typography and the page layout.'),
    'Riley': ('Editor & first reader', ' In this room you read the book as its first reader, in the reader and in order, and as its editor: continuity, voice, pace, page count, the pictures in their '
              'places, the errors of the page.'),
}


def role_of(project, agent):
    """The role text of a teammate in this room: the cast's for a story, their own otherwise."""
    return CAST[agent['name']][0] if is_story(project) and agent['name'] in CAST else agent['role']


def personality_of(project, agent):
    return agent['personality'] + (CAST[agent['name']][1] if is_story(project) and agent['name'] in CAST else '')


# ---- Discovery, written for a book ----------------------------------------------------------------------------------
DISCOVERY = {
    'sota': dict(context=('DISCOVERY, before anything is proposed: the comparable books. Find what exists for what this customer asks (research tools: web_search, skim_url, fetch_url; your own '
                          'knowledge when the net is off), and write {path}:\n'
                          '1. The comparison set: three to six novels or novellas of this kind and length, in the customer\'s own world, each in two lines: what it is, what it does best '
                          '(structure, voice, pacing, how its pictures are used if it has them).\n'
                          '2. THE BAR TO BEAT: what the best of them do, as measurable qualities this book must match or beat (chapter length and count for the page count asked, '
                          'scenes per chapter, a turn per chapter, dialogue share, how often a picture, the first page\'s hook). Ten lines at most, each checkable.\n'
                          '3. What they get wrong that this book can do better, from the customer\'s words.\n'
                          '4. The three biggest risks of writing to that bar here (continuity over twenty chapters, voice drift, the page count, pictures that do not match), each with '
                          'the probe that would retire it.\nShort, concrete, sourced. Report ready when the file renders.'),
                 criteria=['{path} exists and renders', 'A comparison set of three to six books of the kind asked, each with what it does best', 'A bar to beat of at most ten measurable qualities',
                           'The three biggest risks of a long illustrated story, each with the probe that would retire it']),
    'tools': dict(context=('DISCOVERY, before anything is proposed: the tools of a book read in a browser. Inventory and probe, and write {path}:\n'
                           '1. How index.html renders chapters kept as Markdown files under content/chapter/ offline (a small renderer written by us: headings, paragraphs, emphasis, '
                           'a picture with a caption, a scene break), how it counts words and pages (a page is {words} words; window.__book() returns {{chapters:[{{title,words}}],words,pages}}), '
                           'how it prints the whole book with page numbers (CSS paged media), which fonts are available offline, how pictures load from assets/.\n'
                           '2. PROBES under probes/: the renderer on a 1,500-word sample with a picture; the print preview; the page counter.\n'
                           '3. The recommended structure in five lines. Report ready when the file renders and the probes are in the workspace.'),
                  criteria=['{path} exists and renders', 'A probe of the Markdown renderer, the page counter and the print stylesheet under probes/', 'A recommended structure in five lines']),
    'design': dict(context=('DISCOVERY, before anything is proposed: the pictures and the page. Look at what the customer gave (their pictures and links are in the dossier; open each with '
                            'read_file) and at the best illustrated books of this kind, and write {path}:\n'
                            '1. For each customer picture: what gives it its quality, in measurable terms (medium, palette, light, how much of the frame the figures take, detail).\n'
                            '2. Three to five illustrated books or illustrators of the kind (named): how their pictures sit with the text, how their people stay the same from picture to picture, '
                            'how the cover works.\n'
                            '3. THE DESIGN BAR: ten lines at most, each a checkable quality of this book\'s pictures and pages (one medium throughout, the cast recognisable in every picture, '
                            'one full-page picture per chapter, the cover, the typography at reading size, captions). Report ready when the file renders.'),
                   criteria=['{path} exists and renders', 'Each customer picture analysed in measurable terms', 'Three to five named illustrated books or illustrators with how their pictures work',
                             'A design bar of at most ten checkable qualities']),
}


def discovery(spec, project):
    """(context, criteria) of a discovery document for this project: the book's texts for a story, the spec's otherwise."""
    if is_story(project) and spec['key'] in DISCOVERY:
        d = DISCOVERY[spec['key']]
        return d['context'].replace('{words}', str(WORDS_PER_PAGE)), d['criteria']
    return spec['context'], spec['criteria']


# ---- The proposal: a story bible and the book's design ----------------------------------------------------------------
ARCHITECTURE = ('THE STORY BIBLE (this product is a book; docs/architecture.md is its bible, written by you, the author, from the comparable books, the tools probed and the design bar). It holds: '
                'PREMISE in two lines and THEME in one; THE CAST (each person: name, age, what they want, what they fear, how they speak in two tics, their look in five words: the look '
                'feeds the illustrator\'s cast sheet; no character shares a name with anyone on this team, Theo, Mara, Linus, Ada, Riley or Cleo, nor with the customer); PLACES; TIMELINE; POINT OF VIEW AND TENSE; STYLE RULES (sentence length, dialogue, what the prose never does); THE OUTLINE: '
                'the chapters, numbered, as many as the page count asks ({pages} words a page; a chapter of {low} to {high} words), each with its title, its purpose, what changes by its end, '
                'its scenes in order, THE IMAGE MOMENT (one sentence an illustrator can paint: who, where, light, action) and the facts it establishes; THE CONTINUITY LEDGER: every chapter '
                'file begins with front matter between two lines of three dashes: title, summary (three lines), facts (bullets: names, places, objects, dates, states established here), '
                'threads (bullets: what is open), image (the image moment), caption; THE READER\'S CONTRACT: the content interface has two kinds, "chapter" (content/chapter/NN-slug.md) and '
                '"illustration" (assets/ch-NN.png), the reader lists them in order, window.__book() returns {{chapters:[{{title,words}}],words,pages}}, and index.html?print=1 lays the whole book out '
                'as the print stylesheet would (page breaks before chapters, page numbers, no picture split) so that a check can see the print without a printer; a chapter whose picture file does not exist yet '
                'is still a registered chapter: the reader shows its caption in an empty frame and the self-check lists the chapter as a unit and the picture as not yet made, never as a failure '
                '(the picture is made after the chapter, from its image line; a chapter that waits for its picture and a picture that waits for its chapter is a deadlock the office has seen). Beyond that the document states GOALS AND '
                'NON-GOALS, ALTERNATIVES (two structures considered and the one chosen), THE BAR (how the outline reaches each line of the bar to beat), ACCEPTANCE EXAMPLES (given / when / then '
                'for the reader: the table of contents, a chapter page, the page counter, the print), DEFINITION OF DONE for a chapter (within its length, front matter complete, continuity '
                'checked against the ledger of the chapters before it, read once as a reader, its picture in place with its caption) and THE RISK RETIRED FIRST (continuity: the ledger '
                'proven on chapters 1 to 3).')
DESIGN = ('THE BOOK\'S DESIGN (quality path, a story). The proposal is made of real pictures: before the presentation make at the art station (make_image, under design/) THE CAST SHEET '
          '(the main characters of the bible standing in a row, full figure, in the book\'s one medium, on a plain background: the picture every illustration of them starts from, with '
          'variation_of), two or three SAMPLE ILLUSTRATIONS of image moments of the outline (shape=wide or tall as the page asks), THE COVER, and a spread of the reader at reading size '
          '(typography, margins, a picture with its caption); twelve pictures at most. The presentation page shows each beside the line of the design bar it meets. The customer\'s delegate '
          'judges these pictures as the customer would; a placeholder is missing. A painting may be made with local=true (the machine\'s own model, fast) or with the endpoint\'s model; '
          'one hand throughout.')
PROPOSAL_LOOK = ('THE PROPOSAL OF A BOOK. Read '+'docs/state-of-the-art.md'+' and the first part of docs/architecture.md, which is the story bible (premise, cast, outline), then the design '
                 'below (the cast sheet, the sample illustrations, the cover, the spread). Judge as the customer, a reader: (1) would they want to read this book from its premise and its '
                 'first chapters\' outline, and does it beat the comparable books; (2) are these the pictures of its world, in one hand, with people they could recognise from one picture '
                 'to the next; (3) what the outline gives up that the reader would miss. Begin a change with "Design:" or "Proposal:".\n')

# ---- The rounds: chapters in order ------------------------------------------------------------------------------------
PLAN_FIRST = ('ROUND 1 OF A BOOK IS ITS FIRST CHAPTERS. The base is the reader with the table of contents, the page counter and the print stylesheet, and nothing written. This round: chapters '
              '1 to 3 written and illustrated, readable in order: one item per chapter (kind "chapter", owner Mara, file content/chapter/NN-slug.md, each after the one before it: '
              'the story so far is read from the chapters on disk) and one item per illustration (kind "illustration", owner Ada, file assets/ch-NN.png, after its chapter; a chapter is done '
              'before its picture exists: the reader and the self-check accept a chapter whose picture is not yet made), with the '
              'cover and the cast sheet as items of Ada\'s if the design\'s are not yet under assets/. The check then reads the book as a reader.\n')
PLAN_LATER = ('THE CHAPTERS IN ORDER. Plan the next chapters of the outline (kind "chapter", owner Mara, each after the one before it) with their illustrations (kind "illustration", owner Ada, '
              'after their chapter), as many as the level\'s items allow at two items a chapter; never a chapter before the one that precedes it exists; a revision of an existing chapter '
              'is a core item on its file. The book ends when the outline does: the last round holds the last chapter and the ending the reader was promised.\n')
CHAPTER_ITEM = ('THIS ITEM IS A CHAPTER OF THE BOOK. Read the bible (docs/architecture.md) for this chapter\'s outline entry and the style rules, then write the chapter in the bible\'s voice: '
                '{low} to {high} words unless the outline says otherwise, the scenes as outlined, ending on its turn. The file begins with front matter between two lines of three dashes: '
                'title, summary (three lines), facts (bullets: names, places, objects, dates, states established here), threads (bullets: what is open), image (one sentence for the '
                'illustrator: who, where, light, action), caption (one line under the picture). Then the chapter, in Markdown, with a scene break as a line holding three asterisks. '
                'Before you report ready, read it once as a reader against THE STORY SO FAR below: no name, place, date or fact may contradict it; then open the reader and see the chapter '
                'in its place.\n\nTHE STORY SO FAR (from the chapters on disk):\n{so_far}')
ILLUSTRATION_ITEM = ('THIS ITEM IS A CHAPTER\'S ILLUSTRATION. Read the chapter file ({chapter}): its front matter\'s image line is the moment to paint and its caption the caption. Make the picture '
                     'at the art station in the book\'s one hand (the design\'s medium and palette), shape wide or tall as the page layout asks; when a cast member is in it, variation_of '
                     'the cast sheet ({cast}) so they are the same person as in every other picture, and that is the endpoint\'s image model (local=false): the machine\'s own model does not take a source '
                     'and loses the faces; local=true serves a picture of a place, a sea, a sky or an object with no named person in it. Two tries, then keep the better one. Look at it beside the '
                     'sample illustrations and the chapter\'s moment before you report ready; make it once more if the people or the light are wrong. If the reader keeps a registry of chapters, '
                     'register this chapter with its plate here: after this item the self-check lists the chapter and the picture (a written chapter is done before its picture; the '
                     'picture\'s item puts both in the book).')
CHECK = ('THIS PRODUCT IS A BOOK: read it as its first reader, in the reader (index.html) and in order, not from the files. In `user`: the first page\'s pull; where you were lost, bored or '
         'moved; the pace of the chapters; the voice (one voice, or several). CONTINUITY is a defect of severity high: list every name, place, date or fact that contradicts an earlier chapter '
         'or the bible, with both places. THE PAGE COUNT: window.__book() and your own count (words / '+str(WORDS_PER_PAGE)+'), against the brief. THE PICTURES: every chapter has its picture in '
         'its place, it shows the chapter\'s image moment, the people are the same from picture to picture; the cover. A picture per chapter is observed when the page holds one loaded figure with '
         'a caption for every chapter (count them in the page: the figures, their natural widths, their captions) and you have looked at three of them beside their chapters\' image lines: say '
         'works, not "not observed", when both hold. THE PRINT is observed with browser_test\'s print step ({"action":"print"}): it prints the whole book to PDF as the Print command would and reports the '
         'pages and the figures in the print layout; a book printing to a page count near its estimate with every plate laid out is observed printed, and index.html?print=1 shows the layout in a tall screenshot; '
         'a browser without a printer is not a reason to leave the line unobserved. In `engineering`: the reader\'s console errors, its load time, the pictures\' sizes.\n')
NO_CHAPTERS = 'none yet: this is the first chapter.'


# ---- The continuity ledger: the chapters' front matter ---------------------------------------------------------------
# A word, for the chapter counts shared with the AbstractOffice room package (contract section 2, 2026-12-23): each Han, Hiragana or
# Katakana character is one word (Hangul stays out: Korean spaces its words); anything else is a run of word characters, apostrophes and
# hyphens that holds at least one letter or digit, so bare marks ("-", "''", "_") are not words. English prose counts are unchanged.
EMPTY_LIST = ('[]', 'none', '-', '~', 'null')   # what a writer puts after `facts:` or `threads:` to say there are none
CJK = '[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]'
WORD = re.compile(rf"{CJK}|(?:(?!{CJK})[\w'’-])*(?:(?!{CJK}|_)\w)(?:(?!{CJK})[\w'’-])*")


def front_matter(text):
    """The front matter of a chapter file as a dict (title, summary, facts, threads, image, caption) and the body's word count.
    Lenient: `key: value` lines, bullets under a key, between the first two lines of three dashes."""
    lines = str(text or '').lstrip('\ufeff').splitlines()   # a byte-order mark some editors write is not the first fence's business (contract section 2)
    meta = dict(title='', summary='', facts=[], threads=[], image='', caption='')
    body_from = 0
    if lines and lines[0].strip() == '---':
        key = None
        for i, line in enumerate(lines[1:], 1):
            if line.strip() == '---': body_from = i + 1; break
            m = re.match(r'^([A-Za-z_]+)\s*:\s*(.*)$', line)
            if m and m.group(1).lower() in meta:
                key = m.group(1).lower(); value = m.group(2).strip()
                if key in ('facts', 'threads'):
                    if value and value.strip().lower() not in EMPTY_LIST: meta[key].append(value.lstrip('-* ').strip())   # `facts: []` and `facts: none` are empty lists, not a bullet
                else: meta[key] = value
            elif key and re.match(r'^\s*[-*]\s+', line):
                if key in ('facts', 'threads'): meta[key].append(re.sub(r'^\s*[-*]\s+', '', line).strip())
                else: meta[key] = (meta[key] + ' ' + line.strip().lstrip('-* ')).strip()
            elif key and line.strip() and key not in ('facts', 'threads'): meta[key] = (meta[key] + ' ' + line.strip()).strip()
        else: body_from = 0; meta = dict(title='', summary='', facts=[], threads=[], image='', caption='')   # no closing fence: no front matter, the whole file is the body (contract section 2)
    body = '\n'.join(lines[body_from:]) if body_from else '\n'.join(lines)
    meta['words'] = len(WORD.findall(body))
    return meta


def chapters(workspace):
    """The chapters on disk, in order of their file names, each with its front matter and word count."""
    folder = Path(workspace) / CHAPTER_DIR
    if not folder.is_dir(): return []
    out = []
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() not in ('.md', '.markdown') or not p.is_file(): continue
        try: meta = front_matter(p.read_text(encoding='utf-8', errors='replace'))
        except OSError: continue
        meta['file'] = (Path(CHAPTER_DIR) / p.name).as_posix(); out.append(meta)
    return out


def so_far(workspace, before=None, most_words=3000):
    """The story so far for the chapter at `before` (a file path under content/chapter/): the earlier chapters' titles, summaries,
    facts and open threads, oldest first, the latest kept whole when the digest must be cut."""
    rows = []
    for c in chapters(workspace):
        if before and c['file'] >= before: break
        facts = '; '.join(c['facts'][:12]) if c['facts'] else '(no facts recorded)'
        threads = '; '.join(c['threads'][:8]) if c['threads'] else 'none'
        rows.append(f"- {c['file']} — {c['title'] or 'untitled'} ({c['words']} words). {c['summary'] or '(no summary)'} Facts: {facts}. Open: {threads}.")
    if not rows: return NO_CHAPTERS
    text = '\n'.join(rows)
    while len(text.split()) > most_words and len(rows) > 1:
        rows = ['- (earlier chapters left out of this digest; their facts stand in the ledger: read their front matter with read_file if you need them)'] + rows[2:] if not rows[0].startswith('- (earlier') else rows[:1] + rows[2:]
        text = '\n'.join(rows)
    return text


def chapter_written(path, least_words=900):
    """A chapter file is written: its front matter has a title, a summary, at least one fact (the ledger the next chapters are written from), an image
    line and a caption (our rooms always seat an illustrator), and its body has at least `least_words` words. Threads may be empty: a last chapter closes them."""
    try: meta = front_matter(Path(path).read_text(encoding='utf-8', errors='replace'))
    except OSError: return False
    return bool(meta['title'] and meta['summary'] and meta['facts'] and meta['image'] and meta['caption']) and meta['words'] >= least_words


def cast_sheet(workspace):
    """The cast sheet's path when the room has one (under assets/ first, then the design's), else the first candidate."""
    for rel in CAST_SHEETS:
        if (Path(workspace) / rel).is_file(): return rel
    return CAST_SHEETS[0]


def is_chapter_item(item):
    """A chapter item by its kind or by its file: a rewrite of a chapter is a core item on the same file."""
    return (item or {}).get('kind') == 'chapter' or str((item or {}).get('file') or '').startswith(CHAPTER_DIR + '/')


def is_illustration_item(item):
    return (item or {}).get('kind') == 'illustration' or bool(re.match(r'^assets/ch-?\d+.*\.png$', str((item or {}).get('file') or '')))


def chapter_item_add(workspace, item):
    """What a chapter item's request adds: the chapter's rules and the story so far."""
    return CHAPTER_ITEM.format(low=CHAPTER_WORDS[0], high=CHAPTER_WORDS[1], so_far=so_far(workspace, before=item.get('file')))


def illustration_item_add(workspace, item):
    """What an illustration item's request adds: the chapter it paints and the cast sheet it starts from."""
    stem = re.match(r'^(?:ch-?)?(\d+)', Path(item.get('file') or '').stem)
    chapter = next((c['file'] for c in chapters(workspace) if stem and re.match(r'^0*' + str(int(stem.group(1))) + r'\b', Path(c['file']).stem.lstrip('0') or '0')), None)
    if chapter is None and stem:
        chapter = next((c['file'] for c in chapters(workspace) if Path(c['file']).stem.startswith(stem.group(1))), None)
    return ILLUSTRATION_ITEM.format(chapter=chapter or f'the chapter under {CHAPTER_DIR}/ this picture belongs to (list_files)', cast=cast_sheet(workspace))


def plan_add(rounds):
    """What the plan's head says in a story room: the first chapters, then the chapters in order."""
    return PLAN_FIRST if not rounds else PLAN_LATER


def architecture_add():
    return ARCHITECTURE.format(pages=WORDS_PER_PAGE, low=CHAPTER_WORDS[0], high=CHAPTER_WORDS[1])
