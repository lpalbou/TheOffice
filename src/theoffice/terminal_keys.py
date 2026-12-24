"""Named terminal key encodings, independent of the host PTY implementation."""

MAX_ACTIONS = 64
KEYS = {'Enter':'\r', 'Tab':'\t', 'Escape':'\x1b', 'Backspace':'\x7f',
        'Up':'\x1b[A', 'Down':'\x1b[B', 'Right':'\x1b[C', 'Left':'\x1b[D'}
KEYS.update({f'Ctrl+{chr(letter)}':chr(letter-64) for letter in range(ord('A'),ord('Z')+1)})
