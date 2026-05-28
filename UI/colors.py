from enum import IntEnum


class Color(IntEnum):
    BLACK = 0
    DARK_BLUE = 1
    DARK_GREEN = 2
    DARK_CYAN = 3
    DARK_RED = 4
    DARK_MAGENTA = 5
    DARK_YELLOW = 6
    GRAY = 7
    DARK_GRAY = 8
    BLUE = 9
    GREEN = 10
    CYAN = 11
    RED = 12
    MAGENTA = 13
    YELLOW = 14
    WHITE = 15


_ANSI = {
    Color.BLACK: 30,
    Color.DARK_BLUE: 34,
    Color.DARK_GREEN: 32,
    Color.DARK_CYAN: 36,
    Color.DARK_RED: 31,
    Color.DARK_MAGENTA: 35,
    Color.DARK_YELLOW: 33,
    Color.GRAY: 37,
    Color.DARK_GRAY: 90,
    Color.BLUE: 94,
    Color.GREEN: 92,
    Color.CYAN: 96,
    Color.RED: 91,
    Color.MAGENTA: 95,
    Color.YELLOW: 93,
    Color.WHITE: 97,
}


def ansi_fg(color: Color) -> str:
    return f"\033[{_ANSI[color]}m"


RESET = "\033[0m"
