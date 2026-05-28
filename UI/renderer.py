import sys

from Entities.player import Player
from Map.dungeon_level import DungeonLevel
from Map.tile import TileType
from UI.colors import Color, RESET, ansi_fg
from UI.message_log import MessageLog


MAP_WIDTH = 30
MAP_HEIGHT = 18
CELLS_PER_TILE = 2
MAP_PIXEL_WIDTH = MAP_WIDTH * CELLS_PER_TILE
SIDEBAR_WIDTH = 20
LOG_HEIGHT = 5
TOTAL_WIDTH = MAP_PIXEL_WIDTH + SIDEBAR_WIDTH
TOTAL_HEIGHT = MAP_HEIGHT + LOG_HEIGHT


def _move(x: int, y: int) -> str:
    return f"\033[{y + 1};{x + 1}H"


class Renderer:
    def __init__(self):
        self._glyph_buf: list[list[str]] = [[" "] * TOTAL_HEIGHT for _ in range(TOTAL_WIDTH)]
        self._color_buf: list[list[Color]] = [[Color.GRAY] * TOTAL_HEIGHT for _ in range(TOTAL_WIDTH)]
        self._prev_glyph: list[list[str]] = [[" "] * TOTAL_HEIGHT for _ in range(TOTAL_WIDTH)]
        self._prev_color: list[list[Color]] = [[Color.GRAY] * TOTAL_HEIGHT for _ in range(TOTAL_WIDTH)]
        self._first_frame = True

    def render(self, level: DungeonLevel, player: Player, log: MessageLog):
        self._clear_buffer()
        self._draw_map(level)
        self._draw_entities(level, player)
        self._draw_sidebar(player)
        self._draw_log(log)
        self._flush()

    def reset(self):
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()
        self._first_frame = True

    def draw_transient(self, tile_x: int, tile_y: int, glyph: str, color: Color):
        px = tile_x * CELLS_PER_TILE
        if px < 0 or px + 1 >= TOTAL_WIDTH or tile_y < 0 or tile_y >= TOTAL_HEIGHT:
            return
        sys.stdout.write(_move(px, tile_y) + ansi_fg(color) + glyph + RESET)
        sys.stdout.flush()
        self._prev_glyph[px][tile_y] = glyph
        self._prev_color[px][tile_y] = color
        if px + 1 < TOTAL_WIDTH:
            self._prev_glyph[px + 1][tile_y] = ""
            self._prev_color[px + 1][tile_y] = color

    def _clear_buffer(self):
        for x in range(TOTAL_WIDTH):
            for y in range(TOTAL_HEIGHT):
                self._glyph_buf[x][y] = " "
                self._color_buf[x][y] = Color.GRAY

    def _put_tile(self, tx: int, ty: int, glyph: str, color: Color):
        px = tx * CELLS_PER_TILE
        if px < 0 or px + 1 >= TOTAL_WIDTH or ty < 0 or ty >= TOTAL_HEIGHT:
            return
        self._glyph_buf[px][ty] = glyph
        self._color_buf[px][ty] = color
        self._glyph_buf[px + 1][ty] = ""
        self._color_buf[px + 1][ty] = color

    def _draw_map(self, level: DungeonLevel):
        w = min(MAP_WIDTH, level.width)
        h = min(MAP_HEIGHT, level.height)
        for x in range(w):
            for y in range(h):
                t = level.tiles[x][y]
                if not t.explored:
                    continue
                if t.type == TileType.WALL:
                    g = "██"
                    c = Color.DARK_CYAN if t.visible else Color.DARK_BLUE
                elif t.type == TileType.FLOOR:
                    g = "··"
                    c = Color.DARK_YELLOW if t.visible else Color.DARK_GRAY
                elif t.type == TileType.STAIRS_DOWN:
                    g = ">>"
                    c = Color.YELLOW if t.visible else Color.DARK_YELLOW
                elif t.type == TileType.STAIRS_UP:
                    g = "<<"
                    c = Color.WHITE if t.visible else Color.GRAY
                elif t.type == TileType.FOUNTAIN:
                    g = "⛲ "
                    c = Color.CYAN if t.visible else Color.DARK_CYAN
                else:
                    continue
                self._put_tile(x, y, g, c)

    def _draw_entities(self, level: DungeonLevel, player: Player):
        for ie in level.items:
            if ie.x >= MAP_WIDTH or ie.y >= MAP_HEIGHT:
                continue
            if not level.tiles[ie.x][ie.y].visible:
                continue
            self._put_tile(ie.x, ie.y, ie.item.glyph, ie.item.color)
        for m in level.monsters:
            if not m.is_alive:
                continue
            if m.x >= MAP_WIDTH or m.y >= MAP_HEIGHT:
                continue
            if not level.tiles[m.x][m.y].visible:
                continue
            self._put_tile(m.x, m.y, m.glyph, m.color)
        if player.x < MAP_WIDTH and player.y < MAP_HEIGHT:
            self._put_tile(player.x, player.y, player.glyph, player.color)

    def _draw_sidebar(self, player: Player):
        sx = MAP_PIXEL_WIDTH
        self._write_at(sx + 1, 0, "-- STATUS --", Color.YELLOW)
        self._write_at(sx + 1, 1, f"Depth: {player.depth} (max {player.max_depth})", Color.WHITE)
        if player.hp <= player.max_hp // 3:
            hp_color = Color.RED
        elif player.hp <= player.max_hp * 2 // 3:
            hp_color = Color.YELLOW
        else:
            hp_color = Color.GREEN
        self._write_at(sx + 1, 2, f"HP:    {player.hp}/{player.max_hp}", hp_color)
        self._write_at(sx + 1, 3, f"ATK:   {player.attack}", Color.WHITE)
        self._write_at(sx + 1, 4, f"Kills: {player.kills}", Color.WHITE)
        self._write_at(sx + 1, 5, f"Score: {player.score}", Color.CYAN)

        self._write_at(sx + 1, 7, "-- KEYS --", Color.YELLOW)
        self._write_at(sx + 1, 8, "arrows: move", Color.GRAY)
        self._write_at(sx + 1, 9, "g: pick up", Color.GRAY)
        self._write_at(sx + 1, 10, "i: inventory", Color.GRAY)
        self._write_at(sx + 1, 11, "z: zap wand", Color.GRAY)
        self._write_at(sx + 1, 12, ">: descend", Color.GRAY)
        self._write_at(sx + 1, 13, "<: ascend", Color.GRAY)
        self._write_at(sx + 1, 14, "q: quit", Color.GRAY)

        self._write_at(sx + 1, 15, "Weapon:", Color.YELLOW)
        weapon_name = player.inventory.equipped_weapon.display_name if player.inventory.equipped_weapon else "(fists)"
        self._write_at(sx + 1, 16, weapon_name, Color.CYAN)
        wand_name = player.inventory.equipped_wand.display_name if player.inventory.equipped_wand else "(none)"
        self._write_at(sx + 1, 17, f"Wand: {wand_name}", Color.MAGENTA)

    def _draw_log(self, log: MessageLog):
        y = MAP_HEIGHT
        self._write_at(0, y, "-" * TOTAL_WIDTH, Color.DARK_GRAY)
        row = 0
        for text, color in log.recent:
            if row >= LOG_HEIGHT - 1:
                break
            self._write_at(0, y + 1 + row, text, color)
            row += 1

    def _write_at(self, x: int, y: int, text: str, color: Color):
        if y < 0 or y >= TOTAL_HEIGHT:
            return
        for i, ch in enumerate(text):
            if x + i >= TOTAL_WIDTH:
                break
            if x + i < 0:
                continue
            self._glyph_buf[x + i][y] = ch
            self._color_buf[x + i][y] = color

    def _flush(self):
        out = []
        last_color: Color | None = None
        for y in range(TOTAL_HEIGHT):
            x = 0
            while x < TOTAL_WIDTH:
                glyph = self._glyph_buf[x][y]
                color = self._color_buf[x][y]
                if (
                    not self._first_frame
                    and glyph == self._prev_glyph[x][y]
                    and color == self._prev_color[x][y]
                ):
                    self._prev_glyph[x][y] = glyph
                    self._prev_color[x][y] = color
                    x += 1
                    continue
                if glyph:
                    out.append(_move(x, y))
                    if color != last_color:
                        out.append(ansi_fg(color))
                        last_color = color
                    out.append(glyph)
                self._prev_glyph[x][y] = glyph
                self._prev_color[x][y] = color
                x += 1
        out.append(RESET)
        sys.stdout.write("".join(out))
        sys.stdout.flush()
        self._first_frame = False
