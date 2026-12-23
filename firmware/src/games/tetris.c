#include "tetris.h"

#include <string.h>

#define COLS 10
#define ROWS 20
#define FULL_ROW ((1u << COLS) - 1u)
#define PIECES 7

#define LINES_PER_LEVEL 10u
#define SCORE_MAX 999999u
#define LINES_MAX 999u

/* Time a resting piece stays movable, unless the fall interval is longer. */
#define LOCK_MS 500u
/* After a longer gap (debugger, mode change) the game continues as if this much time had passed. */
#define DT_MAX_MS 2000u
/* Inputs are ignored for this long after the game ends, so that the score isn't skipped. */
#define GUARD_MS 1200u

static const uint16_t fall_ms[] = {800, 700, 600, 500, 420, 340, 270, 210, 160, 120};
static const uint16_t line_score[] = {0, 100, 300, 500, 800};

/* Four clockwise rotations in a 4x4 box: bit 4 * row + column. */
enum { PIECE_I, PIECE_O, PIECE_T, PIECE_S, PIECE_Z, PIECE_J, PIECE_L };
static const uint16_t shapes[PIECES][4] = {
    {0x00F0, 0x4444, 0x0F00, 0x2222}, /* I */
    {0x0066, 0x0066, 0x0066, 0x0066}, /* O */
    {0x0072, 0x0262, 0x0270, 0x0232}, /* T */
    {0x0036, 0x0462, 0x0360, 0x0231}, /* S */
    {0x0063, 0x0264, 0x0630, 0x0132}, /* Z */
    {0x0071, 0x0226, 0x0470, 0x0322}, /* J */
    {0x0074, 0x0622, 0x0170, 0x0223}, /* L */
};

/* ---- Game state ---- */

static struct {
    uint32_t rng;
    uint32_t score;
    uint32_t timer_ms; /* since the last fall, or since the game ended */
    uint16_t board[ROWS]; /* settled cells, bit = column */
    uint16_t lines;
    uint8_t bag[PIECES];
    uint8_t bag_left;
    uint8_t piece, rot, next;
    int8_t x, y; /* of the 4x4 box */
    bool over;
} g;

static uint32_t random_below(uint32_t n)
{
    g.rng ^= g.rng << 13;
    g.rng ^= g.rng >> 17;
    g.rng ^= g.rng << 5;
    return (uint32_t)(((uint64_t)g.rng * n) >> 32);
}

/* Every group of seven pieces holds each piece once. */
static uint8_t draw_piece(void)
{
    if (g.bag_left == 0) {
        for (uint8_t i = 0; i < PIECES; i++) {
            g.bag[i] = i;
        }
        g.bag_left = PIECES;
    }
    uint32_t i = random_below(g.bag_left);
    uint8_t piece = g.bag[i];
    g.bag_left--;
    g.bag[i] = g.bag[g.bag_left];
    return piece;
}

/* Columns covered by one row of a piece's box. Only valid if the piece is within the side walls. */
static uint32_t piece_row(int row)
{
    uint32_t bits = (shapes[g.piece][g.rot] >> (4 * row)) & 0xFu;
    return (bits << (g.x + 4)) >> 4;
}

/* Rows above the board count as free. */
static bool fits(int rot, int x, int y)
{
    uint32_t shape = shapes[g.piece][rot];
    for (int i = 0; i < 16; i++) {
        if ((shape >> i) & 1u) {
            int cx = x + i % 4;
            int cy = y + i / 4;
            if (cx < 0 || cx >= COLS || cy >= ROWS) {
                return false;
            }
            if (cy >= 0 && (((uint32_t)g.board[cy] >> cx) & 1u)) {
                return false;
            }
        }
    }
    return true;
}

static bool grounded(void)
{
    return !fits(g.rot, g.x, g.y + 1);
}

static uint32_t level(void)
{
    return g.lines / LINES_PER_LEVEL + 1u;
}

/* Value of timer_ms at which the piece falls by one row, or settles if it is grounded. */
static uint32_t wait_ms(void)
{
    const uint32_t steps = sizeof fall_ms / sizeof fall_ms[0];
    uint32_t ms = fall_ms[(level() < steps ? level() : steps) - 1u];
    return (grounded() && ms < LOCK_MS) ? LOCK_MS : ms;
}

static void end_game(void)
{
    g.over = true;
    g.timer_ms = 0;
}

static void spawn(void)
{
    g.piece = g.next;
    g.next = draw_piece();
    g.rot = 0;
    g.x = 3;
    g.y = (g.piece == PIECE_I) ? -1 : 0; /* the top row of its box is empty */
    g.timer_ms = 0;
    if (!fits(g.rot, g.x, g.y)) {
        end_game();
    }
}

static void add_score(uint32_t points)
{
    g.score = (points < SCORE_MAX - g.score) ? g.score + points : SCORE_MAX;
}

static void settle(void)
{
    bool above_top = false;
    for (int row = 0; row < 4; row++) {
        uint32_t bits = piece_row(row);
        if (bits != 0) {
            if (g.y + row < 0) {
                above_top = true;
            } else {
                g.board[g.y + row] = (uint16_t)(g.board[g.y + row] | bits);
            }
        }
    }

    uint32_t cleared = 0;
    int to = ROWS - 1;
    for (int from = ROWS - 1; from >= 0; from--) {
        if (g.board[from] == FULL_ROW) {
            cleared++;
        } else {
            g.board[to--] = g.board[from];
        }
    }
    while (to >= 0) {
        g.board[to--] = 0;
    }

    add_score(line_score[cleared] * level());
    g.lines = (uint16_t)(g.lines + cleared < LINES_MAX ? g.lines + cleared : LINES_MAX);

    if (above_top) {
        end_game();
    } else {
        spawn();
    }
}

static bool try_place(int rot, int x, int y)
{
    if (!fits(rot, x, y)) {
        return false;
    }
    bool was_grounded = grounded();
    g.rot = (uint8_t)rot;
    g.x = (int8_t)x;
    g.y = (int8_t)y;
    if (was_grounded && !grounded()) {
        g.timer_ms = 0; /* slid off a ledge: a full interval until it falls */
    }
    return true;
}

/* If the turned piece doesn't fit, it is pushed off the wall, floor or a neighbour. */
static void rotate(void)
{
    static const int8_t kicks[][2] = {{0, 0}, {-1, 0}, {1, 0}, {0, -1}, {-2, 0}, {2, 0}, {0, -2}};
    if (g.piece == PIECE_O) {
        return;
    }
    size_t count = (g.piece == PIECE_I) ? 7 : 4; /* only the long piece needs two cells */
    int rot = (g.rot + 1) % 4;
    for (size_t i = 0; i < count; i++) {
        if (try_place(rot, g.x + kicks[i][0], g.y + kicks[i][1])) {
            return;
        }
    }
}

static void hard_drop(void)
{
    uint32_t rows = 0;
    while (!grounded()) {
        g.y++;
        rows++;
    }
    add_score(rows);
    settle();
}

static void new_game(void)
{
    uint32_t rng = g.rng;
    memset(&g, 0, sizeof g);
    g.rng = rng;
    g.next = draw_piece();
    spawn();
}

void tetris_init(uint32_t seed)
{
    /* Spread similar seeds apart; the generator must not start at 0. */
    seed = (seed ^ (seed >> 16)) * 0x45D9F3Bu;
    seed ^= seed >> 16;
    g.rng = (seed != 0) ? seed : 1u;
    new_game();
}

static uint32_t step_over(uint32_t inputs, uint32_t dt_ms)
{
    g.timer_ms = (dt_ms < GUARD_MS - g.timer_ms) ? g.timer_ms + dt_ms : GUARD_MS;
    if (g.timer_ms < GUARD_MS) {
        return GUARD_MS - g.timer_ms;
    }
    if ((inputs & (IN_ROTATE | IN_DROP)) == 0) {
        return UINT32_MAX;
    }
    new_game();
    return wait_ms();
}

uint32_t tetris_step(uint32_t inputs, uint32_t dt_ms)
{
    if (g.over) {
        return step_over(inputs, dt_ms);
    }

    g.timer_ms += (dt_ms < DT_MAX_MS) ? dt_ms : DT_MAX_MS;
    for (uint32_t wait = wait_ms(); g.timer_ms >= wait; wait = wait_ms()) {
        if (grounded()) {
            /* The player hasn't seen the next piece yet: it starts with a full interval, and a drop
             * pressed in the meantime was meant for this one. */
            settle();
            inputs &= ~(uint32_t)IN_DROP;
            break;
        }
        g.timer_ms -= wait;
        g.y++;
    }

    if (!g.over) {
        if (inputs & IN_ROTATE) {
            rotate();
        }
        uint32_t sideways = inputs & (IN_LEFT | IN_RIGHT);
        if (sideways == IN_LEFT) {
            try_place(g.rot, g.x - 1, g.y);
        } else if (sideways == IN_RIGHT) {
            try_place(g.rot, g.x + 1, g.y);
        }
        if (inputs & IN_DROP) {
            hard_drop();
        }
    }
    return g.over ? GUARD_MS : wait_ms() - g.timer_ms;
}

/* ---- Drawing ----
 *
 * The screen is composed line by line and compared with what was last sent. A line is two 64-bit
 * words with the leftmost pixel in bit 0; while composing, 1 = black.
 *
 * The board is in the left word and everything else in the right one. The next piece is level with
 * the rows where pieces appear, so that a new piece changes few lines. */

#define SCREEN 128
#define CELL 6
#define BOARD_X 4
#define BOARD_Y 4
#define BOARD_END (BOARD_Y + ROWS * CELL)

/* Panel positions; x counts from the middle of the screen. */
#define PANEL_X 7
#define PANEL_RIGHT 62
#define NEXT_X 38
#define SCORE_Y 34
#define LEVEL_Y 68
#define LINES_Y 102
#define VALUE_DY 10

/* Game over box, from wall to wall. */
#define BOX_X 3
#define BOX_W 61
#define BOX_Y 34
#define BOX_H 60

typedef struct {
    uint64_t left, right;
} line_t;

static uint8_t sent[SCREEN][16];
static bool sent_valid;

static const uint8_t cell_falling[CELL] = {0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0};
static const uint8_t cell_settled[CELL] = {0x1F, 0x11, 0x15, 0x11, 0x1F, 0};

static const struct {
    char c;
    uint8_t rows[7];
} letters[] = {
    {'A', {0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11}},
    {'C', {0x0E, 0x11, 0x01, 0x01, 0x01, 0x11, 0x0E}},
    {'E', {0x1F, 0x01, 0x01, 0x0F, 0x01, 0x01, 0x1F}},
    {'G', {0x0E, 0x11, 0x01, 0x1D, 0x11, 0x11, 0x0E}},
    {'I', {0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x1F}},
    {'L', {0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x1F}},
    {'M', {0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11}},
    {'N', {0x11, 0x13, 0x15, 0x15, 0x19, 0x11, 0x11}},
    {'O', {0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E}},
    {'P', {0x0F, 0x11, 0x11, 0x0F, 0x01, 0x01, 0x01}},
    {'R', {0x0F, 0x11, 0x11, 0x0F, 0x05, 0x09, 0x11}},
    {'S', {0x1E, 0x01, 0x01, 0x0E, 0x10, 0x10, 0x0F}},
    {'T', {0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04}},
    {'V', {0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04}},
    {'X', {0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11}},
    {'Y', {0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04}},
};

static const uint8_t digits[10][11] = {
    {0x3E, 0x7F, 0x63, 0x63, 0x63, 0x63, 0x63, 0x63, 0x63, 0x7F, 0x3E}, /* 0 */
    {0x18, 0x1C, 0x1E, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x7E}, /* 1 */
    {0x3E, 0x7F, 0x63, 0x60, 0x70, 0x38, 0x1C, 0x0E, 0x07, 0x7F, 0x7F}, /* 2 */
    {0x3E, 0x7F, 0x63, 0x60, 0x3C, 0x3C, 0x60, 0x60, 0x63, 0x7F, 0x3E}, /* 3 */
    {0x30, 0x38, 0x3C, 0x36, 0x33, 0x33, 0x7F, 0x7F, 0x30, 0x30, 0x30}, /* 4 */
    {0x7F, 0x7F, 0x03, 0x03, 0x3F, 0x7F, 0x60, 0x60, 0x63, 0x7F, 0x3E}, /* 5 */
    {0x3E, 0x7F, 0x03, 0x03, 0x3F, 0x7F, 0x63, 0x63, 0x63, 0x7F, 0x3E}, /* 6 */
    {0x7F, 0x7F, 0x60, 0x30, 0x30, 0x18, 0x18, 0x0C, 0x0C, 0x06, 0x06}, /* 7 */
    {0x3E, 0x7F, 0x63, 0x63, 0x3E, 0x3E, 0x63, 0x63, 0x63, 0x7F, 0x3E}, /* 8 */
    {0x3E, 0x7F, 0x63, 0x63, 0x63, 0x7F, 0x7E, 0x60, 0x60, 0x7F, 0x3E}, /* 9 */
};

static uint64_t text_row(const char *text, int row)
{
    uint64_t bits = 0;
    if (row < 0 || row >= 7) {
        return 0;
    }
    for (int x = 0; *text != '\0'; text++, x += 6) {
        for (size_t i = 0; i < sizeof letters / sizeof letters[0]; i++) {
            if (letters[i].c == *text) {
                bits |= (uint64_t)letters[i].rows[row] << x;
            }
        }
    }
    return bits;
}

/* Double size, for texts of up to five letters. */
static uint64_t big_text_row(const char *text, int row)
{
    uint64_t bits = (row < 0) ? 0 : text_row(text, row / 2);
    uint64_t wide = 0;
    for (int i = 0; i < 32; i++) {
        wide |= ((bits >> i) & 1u) * (UINT64_C(3) << (2 * i));
    }
    return wide;
}

/* Right-aligned in the panel. */
static uint64_t number_row(uint32_t value, int row)
{
    uint64_t bits = 0;
    if (row < 0 || row >= 11) {
        return 0;
    }
    int x = PANEL_RIGHT;
    do {
        x -= 7;
        bits |= (uint64_t)digits[value % 10u][row] << x;
        x -= 2;
        value /= 10u;
    } while (value != 0);
    return bits;
}

static uint64_t labelled_row(const char *label, uint32_t value, int row)
{
    return (text_row(label, row) << PANEL_X) | number_row(value, row - VALUE_DY);
}

static uint64_t cells_row(uint32_t columns, uint8_t pattern)
{
    uint64_t bits = 0;
    for (int x = 0; columns != 0; columns >>= 1, x += CELL) {
        if (columns & 1u) {
            bits |= (uint64_t)pattern << x;
        }
    }
    return bits;
}

static uint64_t board_row(int y)
{
    int row = (y - BOARD_Y) / CELL;
    int sub = (y - BOARD_Y) % CELL;
    if (sub == CELL - 1) {
        /* Dots between the cells help to judge the column. */
        return (row < ROWS - 1) ? UINT64_C(0x0020820820820820) << BOARD_X : 0;
    }
    uint64_t bits = cells_row(g.board[row], cell_settled[sub]);
    if (!g.over && row >= g.y && row < g.y + 4) {
        bits |= cells_row(piece_row(row - g.y), cell_falling[sub]);
    }
    return bits << BOARD_X;
}

static uint64_t next_row(int y)
{
    int row = (y - BOARD_Y) / CELL + (g.next == PIECE_I ? 1 : 0);
    uint32_t columns = (shapes[g.next][0] >> (4 * row)) & 0xFu;
    return cells_row(columns, cell_falling[(y - BOARD_Y) % CELL]) << NEXT_X;
}

static uint64_t box_row(int row)
{
    if (row < 2 || row >= BOX_H - 2) {
        return (UINT64_C(1) << BOX_W) - 1u;
    }
    uint64_t bits = (big_text_row("GAME", row - 5) << 8) | (big_text_row("OVER", row - 22) << 8);
    if (g.timer_ms >= GUARD_MS) {
        bits |= (text_row("PRESS", row - 40) << 16) | (text_row("TO PLAY", row - 49) << 10);
    }
    return bits;
}

static line_t compose_line(int y)
{
    line_t line = {0, 0};

    if (y == BOARD_Y - 3 || y == BOARD_Y - 2 || y == BOARD_END || y == BOARD_END + 1) {
        line.left = ~UINT64_C(1);
        line.right = 3;
    } else if (y >= BOARD_Y - 1 && y < BOARD_END) {
        line.left = 6;
        line.right = 3;
        if (y >= BOARD_Y) {
            line.left |= board_row(y);
        }
    }
    if (g.over && y >= BOX_Y && y < BOX_Y + BOX_H) {
        line.left &= ~(((UINT64_C(1) << BOX_W) - 1u) << BOX_X);
        line.left |= box_row(y - BOX_Y) << BOX_X;
    }

    if (y >= BOARD_Y && y < BOARD_Y + 2 * CELL) {
        line.right |= next_row(y) | (text_row("NEXT", y - BOARD_Y - 2) << PANEL_X);
    }
    line.right |= labelled_row("SCORE", g.score, y - SCORE_Y);
    line.right |= labelled_row("LEVEL", level(), y - LEVEL_Y);
    line.right |= labelled_row("LINES", g.lines, y - LINES_Y);

    line.left = ~line.left;
    line.right = ~line.right;
    return line;
}

size_t tetris_render(uint8_t *out, bool full)
{
    size_t size = 1;
    full = full || !sent_valid;
    for (int y = 0; y < SCREEN; y++) {
        line_t line = compose_line(y);
        uint8_t pixels[16];
        for (int i = 0; i < 8; i++) {
            pixels[i] = (uint8_t)(line.left >> (8 * i));
            pixels[8 + i] = (uint8_t)(line.right >> (8 * i));
        }
        if (full || memcmp(pixels, sent[y], sizeof pixels) != 0) {
            memcpy(sent[y], pixels, sizeof pixels);
            out[size] = (uint8_t)(y + 1);
            memcpy(&out[size + 1], pixels, sizeof pixels);
            out[size + 17] = 0;
            size += 18;
        }
    }
    sent_valid = true;
    if (size == 1) {
        return 0;
    }
    out[0] = 0x01;
    out[size] = 0;
    return size + 1;
}
