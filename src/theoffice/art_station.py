"""The art station: pictures for the product, made by an image model on the room's endpoint (the `make_image` tool).

Why (the owner's judgement of 20 December 2026 on two rooms of the quality path): "graphically, this still doesn't look
at all like either of the images I provided". Every picture in both products had been drawn by the language model as
vector code; the customer's delegate found the art off course in every verdict, and the designer finally declared the
bar out of reach "for want of an art production capability". The room's endpoint had an image model all along, unused:
with it a sprite sheet, a background plate or a photographic scene is made in under a minute at the density of the
customer's references.

The rules. A prompt describes an ORIGINAL thing: its function, materials, palette, era, lighting, the medium wanted
(16-bit pixel art, photograph, ink). Style words are allowed; a named game, film, artist, studio or brand is not, nor
"like the reference": the customer's pictures set mood and density and are never sent to the image model. A variation
takes only one of the room's own images. Every image is recorded (who, prompt, size, tokens) in project['art'] and told
in the office; a room makes at most ROOM_CAP of them. Images land under assets/ (the product loads them) or design/ (the
proposal shows them), as PNG; a sprite sheet made with slice=true gets an atlas JSON beside it, one frame per island of
opaque pixels in reading order, which the product draws with drawImage at an integer scale."""
import base64
import io
import json
import os
import re

IMAGE_MODELS = ('gpt-image-2', 'gpt-image-1.5', 'gpt-image-1')   # ids the office recognises on an endpoint's model list
ENV_MODEL = 'OFFICE_IMAGE_MODEL'                                   # an override, for an endpoint whose list the office cannot read
LOCAL_ENV = 'OFFICE_IMAGE_LOCAL_MODEL'                             # a model of the machine's own generator (MLX-Gen: `mlxgen generate`), e.g. AbstractFramework/z-image-turbo-8bit
LOCAL_CLI = os.getenv('OFFICE_MLXGEN', 'mlxgen')
LOCAL_STEPS = int(os.getenv('OFFICE_IMAGE_LOCAL_STEPS', '4'))
LOCAL_TIMEOUT = 900
MAGENTA = (255, 0, 255)
MAGENTA_PROMPT = ', isolated on a flat solid magenta background (#FF00FF), nothing else behind it, no shadow on the background'
ROOM_CAP = 120                                                     # images per room; the proposal and eight rounds of items fit well inside
SHAPES = {'square': '1024x1024', 'wide': '1536x1024', 'tall': '1024x1536'}
QUALITIES = ('low', 'medium', 'high')
TIMEOUT = 420                                                      # seconds for one image; the relay took 25 to 50 s per probe
OUTPUT_DIRS = ('assets', 'design')
OWN_SUFFIXES = ('.png', '.jpg', '.jpeg', '.webp')
MIN_PROMPT = 24

# A named world is not ours to draw. The list is not a filter of everything (nothing could be); it sets the norm and catches the names the rooms met.
NAMED = re.compile(r'\b(r[- ]?type|gradius|darius|thunder ?force|metal ?slug|super ?mario|mario|zelda|sonic|pok[eé]mon|star ?wars|star ?trek|halo|doom|starcraft|space ?invaders|galaga|'
                   r'xenon|giger|disney|pixar|ghibli|nintendo|sega|capcom|konami|irem|nasa logo|saturn v|apollo 11)\b', re.I)
BORROWED = re.compile(r'\b(in the style of|styled after|in the manner of|inspired by|like the reference|as in the reference|from the reference|the customer\'?s? (picture|screenshot|photo|image)|'
                      r'copy of|replica of|recreat\w+|faithful to)\b', re.I)

ORIGINAL_ONLY = ('make_image draws only original things: "{found}" names a world, a work, a maker or borrows from the reference. Describe the thing itself instead: what it is for, '
                 'its materials, palette, era, lighting and the medium you want (16-bit pixel art, photograph, ink). The customer\'s pictures set the density and the mood; they are never sent.')
NO_MODEL = ('This room\'s endpoint has no image model (none of '+', '.join(IMAGE_MODELS)+' on its list, '+ENV_MODEL+' is not set) and the machine has none ('+LOCAL_ENV+' is not set): the art '
            'station is closed here. Draw in code with the craft rules of your request, and say in your report that the art was drawn without an image model.')
NO_LOCAL = 'local=true asks the machine\'s own generator and this office has none ('+LOCAL_ENV+' is not set): leave local out to use the endpoint\'s image model.'
CAP_REACHED = 'This room has made its {cap} images. Reuse what is under assets/ and design/ (list_files); the budget of pictures is spent.'
DESIGN_TASK_CAP = 12                                               # pictures one design task may make: a design shows the look in a dozen frames (one drew 25 in a run of seven million tokens)
ITEM_TASK_CAP = 4                                                  # pictures one other task may make: a sheet or plate and its tries
TASK_CAP_REACHED = ('This task has made its {cap} pictures, its share. A design shows the look in a dozen frames: finish the page with what is made and report it. The product\'s own sheets and '
                    'plates are the rounds\' items, one thing a picture item; an item\'s picture gets its tries, not a gallery.')
OWN_ONLY = 'variation_of takes one of the room\'s own images under assets/ or design/ ({suffixes}); {path} is not one. The customer\'s pictures in the dossier are never sent to the image model.'
OTHER_FILE = '{path} exists and this run did not make it: an item makes its own file ({file}); a picture of another item is its owner\'s to make again.'
WHERE = 'make_image saves PNG files under assets/ (what the product loads) or design/ (what the proposal shows); {path} is elsewhere.'
MADE = 'Made an image at the art station: {path} ({width}×{height}{frames}) for {what}. Prompt: {prompt}'


def model_for(endpoint):
    """The image model of an endpoint: its own setting, the first known id on its model list, else the environment's override."""
    endpoint = endpoint or {}
    if endpoint.get('image_model'): return str(endpoint['image_model'])
    found = next((m for m in endpoint.get('models') or [] if m in IMAGE_MODELS), '')
    return found or os.getenv(ENV_MODEL, '')


def check_prompt(prompt):
    """The prompt as sent, or a ValueError that says what to describe instead."""
    text = ' '.join(str(prompt or '').split())
    if len(text) < MIN_PROMPT: raise ValueError(f'Describe the picture in at least {MIN_PROMPT} characters: what it is, its materials, palette, lighting and medium.')
    hit = NAMED.search(text) or BORROWED.search(text)
    if hit: raise ValueError(ORIGINAL_ONLY.format(found=hit.group(0)))
    return text


def check_request(shape, quality, pixel_size, colors):
    """The options as integers and known words, or a ValueError naming the expected form."""
    if shape not in SHAPES: raise ValueError('shape is one of ' + ', '.join(f'{k} ({v})' for k, v in SHAPES.items()) + '.')
    if quality not in QUALITIES: raise ValueError('quality is low, medium or high.')
    def whole(value, name, low, high):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value): raise ValueError(f'{name} is a whole number: 0 to leave it, else {low} to {high}.')
        value = int(value)
        if value and not low <= value <= high: raise ValueError(f'{name} is 0 or from {low} to {high}.')
        return value
    return whole(pixel_size, 'pixel_size', 32, 1024), whole(colors, 'colors', 2, 256)


def generate(base_url, api_key, model, prompt, size, transparent, quality, source=None):
    """One image from an OpenAI-compatible images endpoint: (PNG bytes, usage). With `source` (bytes of one of the room's own images) the edits route makes a variation."""
    import requests
    headers = {'Authorization': 'Bearer ' + api_key} if api_key else {}
    url = base_url.rstrip('/') + ('/images/edits' if source else '/images/generations')
    fields = dict(model=model, prompt=prompt, size=size, quality=quality, n=1)
    if transparent: fields.update(background='transparent', output_format='png')
    try:
        if source: r = requests.post(url, headers=headers, data={k: str(v) for k, v in fields.items()}, files={'image': ('source.png', source, 'image/png')}, timeout=TIMEOUT)
        else: r = requests.post(url, headers=headers, json=fields, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ValueError(f'The image model did not answer: {str(exc)[:200]}. Try once more; if it fails again, report it and go on with what exists.')
    try: body = r.json()
    except ValueError: body = {}
    if r.status_code >= 400 or 'error' in body:
        message = body.get('error', {}).get('message') if isinstance(body.get('error'), dict) else body.get('error') or r.text
        raise ValueError(f'The image model refused ({r.status_code}): {str(message)[:300]}')
    data = (body.get('data') or [{}])[0]
    if not data.get('b64_json'): raise ValueError('The image model returned no picture.')
    return base64.b64decode(data['b64_json']), body.get('usage') or {}


def local_model():
    """The machine's own image model, when the office names one."""
    return os.getenv(LOCAL_ENV, '')


def local_generate(model, prompt, size, transparent=False, source=None, seed=None, cli=None, run=None):
    """One picture from the machine's own generator (MLX-Gen's `mlxgen generate`): (PNG bytes, usage with zero tokens). A transparent picture is asked on a flat
    magenta background, which key_out removes; `source` (bytes of one of the room's own images) makes an image-to-image variation."""
    import subprocess, tempfile, random
    width, height = size.split('x')
    text = prompt + (MAGENTA_PROMPT if transparent else '')
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, 'picture.png')
        command = [cli or LOCAL_CLI, 'generate', '--model', model, '--prompt', text, '--width', width, '--height', height, '--steps', str(LOCAL_STEPS), '--seed', str(seed if seed is not None else random.randint(1, 10**6)), '--output', out]
        if source:
            src = os.path.join(folder, 'source.png'); open(src, 'wb').write(source); command += ['--image-path', src, '--image-strength', '0.4']
        try: done = (run or subprocess.run)(command, capture_output=True, text=True, timeout=LOCAL_TIMEOUT)
        except FileNotFoundError: raise ValueError(f'The machine\'s generator ({cli or LOCAL_CLI}) is not installed where the office runs; leave local out to use the endpoint\'s image model.')
        except subprocess.TimeoutExpired: raise ValueError(f'The machine\'s generator took longer than {LOCAL_TIMEOUT} s; try a smaller picture or the endpoint\'s model.')
        if getattr(done, 'returncode', 1) or not os.path.isfile(out):
            raise ValueError('The machine\'s generator failed: ' + str(getattr(done, 'stderr', '') or getattr(done, 'stdout', ''))[-400:].strip())
        return open(out, 'rb').read(), dict(total_tokens=0, local=True)


def key_out(picture, color=MAGENTA, tolerance=72):
    """The picture with the pixels near `color` made transparent (a flat background the local generator was asked for), the edge softened by distance."""
    import numpy as np
    data = np.asarray(picture.convert('RGBA')).astype(int)
    distance = np.sqrt(((data[:, :, :3] - np.array(color)) ** 2).sum(axis=2))
    alpha = np.clip((distance - tolerance * 0.5) / (tolerance * 0.5), 0, 1)
    data[:, :, 3] = (data[:, :, 3] * alpha).astype(int)
    from PIL import Image
    return Image.fromarray(data.astype('uint8'), 'RGBA')


def finish(png, pixel_size=0, colors=0):
    """The picture as RGBA, reduced for pixel art when asked: BOX-averaged to `pixel_size` on its long side (the product scales it up with nearest-neighbour), then quantised to `colors`."""
    from PIL import Image
    picture = Image.open(io.BytesIO(png)).convert('RGBA')
    if pixel_size and max(picture.size) > pixel_size:
        scale = pixel_size / max(picture.size)
        picture = picture.resize((max(1, round(picture.width * scale)), max(1, round(picture.height * scale))), Image.Resampling.BOX)
    if colors:
        alpha = picture.getchannel('A')
        flat = picture.convert('RGB').quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert('RGBA')
        flat.putalpha(alpha); picture = flat
    return picture


def islands(alpha, threshold=16, min_area=12, gap=2):
    """Bounding boxes (x, y, w, h) of the islands of opaque pixels in an alpha plane (a numpy array), islands within `gap` pixels joined, the smallest dropped, in reading order."""
    import numpy as np
    mask = np.asarray(alpha) > threshold
    parent = {}
    def find(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    def union(i, j):
        i, j = find(i), find(j)
        if i != j: parent[j] = i
    previous = []; boxes = {}; areas = {}
    for y in range(mask.shape[0]):
        xs = np.flatnonzero(mask[y])
        if not len(xs): previous = []; continue
        breaks = np.flatnonzero(np.diff(xs) > 1)
        starts = [int(xs[0])] + [int(xs[b + 1]) for b in breaks]; ends = [int(xs[b]) for b in breaks] + [int(xs[-1])]
        current = []
        for x0, x1 in zip(starts, ends):
            run = (y, x0, x1); parent[run] = run; current.append(run)
            for (py, px0, px1) in previous:
                if px0 <= x1 + gap and px1 >= x0 - gap: union((py, px0, px1), run)
        previous = current
    for run in list(parent):
        root = find(run); y, x0, x1 = run
        b = boxes.get(root)
        boxes[root] = (min(b[0], x0), min(b[1], y), max(b[2], x1), max(b[3], y)) if b else (x0, y, x1, y)
        areas[root] = areas.get(root, 0) + (x1 - x0 + 1)
    found = [list(b) for r, b in boxes.items() if areas[r] >= min_area]
    merged = True
    while merged:   # islands whose boxes touch within the gap are one sprite (an exhaust flame beside its ship)
        merged = False
        for i in range(len(found)):
            for j in range(i + 1, len(found)):
                a, b = found[i], found[j]
                if a[0] <= b[2] + gap and b[0] <= a[2] + gap and a[1] <= b[3] + gap and b[1] <= a[3] + gap:
                    found[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]; del found[j]; merged = True; break
            if merged: break
    found.sort(key=lambda b: (b[1], b[0]))
    rows = []
    for b in found:   # reading order: a row holds the boxes that overlap it vertically by more than a third of their height
        if rows and b[1] < rows[-1]['bottom'] - (b[3] - b[1] + 1) / 3: rows[-1]['boxes'].append(b); rows[-1]['bottom'] = max(rows[-1]['bottom'], b[3] + 1)
        else: rows.append(dict(boxes=[b], bottom=b[3] + 1))
    ordered = [b for row in rows for b in sorted(row['boxes'], key=lambda b: b[0])]
    return [(b[0], b[1], b[2] - b[0] + 1, b[3] - b[1] + 1) for b in ordered]


def scaled(frames, size_from, size_to):
    """Frames found on a picture of `size_from`, on the same picture reduced to `size_to`."""
    if size_from == size_to: return frames
    fx, fy = size_to[0] / size_from[0], size_to[1] / size_from[1]
    out = []
    for x, y, w, h in frames:
        x0, y0 = int(x * fx), int(y * fy); x1, y1 = min(size_to[0], int(-(-(x + w) * fx // 1))), min(size_to[1], int(-(-(y + h) * fy // 1)))
        out.append((x0, y0, max(1, x1 - x0), max(1, y1 - y0)))
    return out


def atlas(image_rel, frames):
    """The atlas JSON text of a sliced sheet: frames named f00, f01, ... in reading order."""
    return json.dumps(dict(image=image_rel, frames=[dict(name=f'f{i:02d}', x=x, y=y, w=w, h=h) for i, (x, y, w, h) in enumerate(frames)],
                           note='Frames are islands of opaque pixels in reading order; draw them with drawImage at an integer scale with imageSmoothingEnabled=false.'), indent=1)


def frames_note(frames):
    """A short account of a sliced sheet for the maker: how many frames and their sizes."""
    if not frames: return 'no frame found (nothing opaque, or the background is not transparent: make it again with transparent=true)'
    sizes = sorted(set((w, h) for _, _, w, h in frames))
    return f'{len(frames)} frames, {"from %d×%d to %d×%d" % (sizes[0][0], sizes[0][1], sizes[-1][0], sizes[-1][1]) if len(sizes) > 1 else "%d×%d" % sizes[0]}'
