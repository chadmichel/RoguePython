import os
import select
import sys
import termios
import tty


KEY_UP = "UP"
KEY_DOWN = "DOWN"
KEY_LEFT = "LEFT"
KEY_RIGHT = "RIGHT"


class RawTerminal:
    def __init__(self):
        self._fd = sys.stdin.fileno()
        self._old = None

    def __enter__(self):
        self._old = termios.tcgetattr(self._fd)
        tty.setraw(self._fd)
        sys.stdout.write("\033[?25l")
        sys.stdout.flush()
        return self

    def __exit__(self, *_):
        sys.stdout.write("\033[?25h\033[0m")
        sys.stdout.flush()
        if self._old is not None:
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old)


_FD = sys.stdin.fileno()


def _read_one() -> str:
    b = os.read(_FD, 1)
    if not b:
        return ""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return ""


def _has_pending(timeout: float = 0.0) -> bool:
    r, _, _ = select.select([_FD], [], [], timeout)
    return bool(r)


def read_key() -> str:
    ch = _read_one()
    if ch == "\x1b":
        if not _has_pending(0.05):
            return ch
        ch2 = _read_one()
        if ch2 == "[" or ch2 == "O":
            if not _has_pending(0.05):
                return ch2
            ch3 = _read_one()
            return {
                "A": KEY_UP,
                "B": KEY_DOWN,
                "C": KEY_RIGHT,
                "D": KEY_LEFT,
            }.get(ch3, ch3)
        return ch2
    return ch
