/* Includes the game itself, to set up positions directly. */
#include <stdio.h>
#include <stdlib.h>

#include "../src/games/tetris.c"

#define CHECK(condition)                                                    \
    do {                                                                    \
        if (!(condition)) {                                                 \
            fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
            exit(1);                                                        \
        }                                                                   \
    } while (0)

static uint8_t lcd[SCREEN][16]; /* what the display shows */
static uint32_t test_rng = 1;

static uint32_t rnd(uint32_t n)
{
    test_rng = test_rng * 1664525u + 1013904223u;
    return (test_rng >> 8) % n;
}

/* Renders, checks the format, updates the simulated display. Returns the number of lines sent. */
static size_t render(bool full)
{
    static uint8_t out[TETRIS_RENDER_MAX];
    size_t size = tetris_render(out, full);
    if (size == 0) {
        CHECK(!full);
        return 0;
    }
    size_t lines = (size - 2) / 18;
    CHECK(size == 2 + 18 * lines && lines >= 1 && lines <= SCREEN);
    CHECK(out[0] == 0x01 && out[size - 1] == 0);
    int previous = 0;
    for (size_t i = 0; i < lines; i++) {
        const uint8_t *line = &out[1 + 18 * i];
        CHECK(line[0] > previous && line[0] <= SCREEN && line[17] == 0);
        previous = line[0];
        CHECK(full || memcmp(lcd[line[0] - 1], &line[1], 16) != 0); /* no needless lines */
        memcpy(lcd[line[0] - 1], &line[1], 16);
    }
    CHECK(!full || lines == SCREEN);
    return lines;
}

/* An empty board with the given piece at its starting position. */
static void setup(uint8_t piece)
{
    tetris_init(1);
    g.next = piece;
    spawn();
}

static void test_first_render(void)
{
    /* Nothing was sent yet, so everything must be, even without `full`. */
    tetris_init(1);
    CHECK(render(false) == SCREEN);
    CHECK(render(false) == 0);
    CHECK(render(true) == SCREEN);
}

static void test_rotation(void)
{
    for (uint8_t piece = 0; piece < PIECES; piece++) {
        setup(piece);
        g.y = 8;
        for (int turn = 1; turn <= 4; turn++) {
            tetris_step(IN_ROTATE, 0);
            CHECK(g.rot == (piece == PIECE_O ? 0 : turn % 4));
            CHECK(g.x == 3 && g.y == 8);
            int cells = 0;
            for (int i = 0; i < 16; i++) {
                cells += (shapes[piece][g.rot] >> i) & 1;
            }
            CHECK(cells == 4);
        }
    }
    /* Clockwise: the T points up, then right. */
    setup(PIECE_T);
    g.y = 8;
    tetris_step(IN_ROTATE, 0);
    CHECK(piece_row(0) == 1u << 4 && piece_row(1) == 3u << 4 && piece_row(2) == 1u << 4);
}

static void test_movement(void)
{
    for (uint8_t piece = 0; piece < PIECES; piece++) {
        for (int rot = 0; rot < 4; rot++) {
            for (int side = 0; side < 2; side++) {
                setup(piece);
                g.rot = (uint8_t)rot;
                g.y = 8;
                for (int i = 0; i < 12; i++) {
                    tetris_step(side ? IN_RIGHT : IN_LEFT, 0);
                }
                uint32_t columns = piece_row(0) | piece_row(1) | piece_row(2) | piece_row(3);
                CHECK(columns & (side ? 1u << (COLS - 1) : 1u));
                CHECK(columns <= FULL_ROW);
            }
        }
    }
    /* Settled cells block; opposite directions cancel out. */
    setup(PIECE_O);
    g.board[1] = (1u << 3) | (1u << 6);
    int x = g.x;
    tetris_step(IN_LEFT, 0);
    CHECK(g.x == x);
    tetris_step(IN_RIGHT, 0);
    CHECK(g.x == x);
    g.board[1] = 0;
    tetris_step(IN_LEFT | IN_RIGHT, 0);
    CHECK(g.x == x);
}

static void test_kicks(void)
{
    /* The long piece can turn at both walls, in both upright positions. */
    static const struct {
        int8_t rot, x, x_after;
    } walls[] = {{1, -2, 0}, {3, -1, 0}, {1, 7, 6}, {3, 8, 6}};
    for (size_t i = 0; i < 4; i++) {
        setup(PIECE_I);
        g.rot = (uint8_t)walls[i].rot;
        g.x = walls[i].x;
        g.y = 8;
        CHECK(fits(g.rot, g.x, g.y));
        tetris_step(IN_ROTATE, 0);
        CHECK(g.rot == (walls[i].rot + 1) % 4 && g.x == walls[i].x_after && g.y == 8);
    }
    /* Off the floor. */
    setup(PIECE_T);
    g.y = ROWS - 2;
    CHECK(grounded());
    tetris_step(IN_ROTATE, 0);
    CHECK(g.rot == 1 && g.y == ROWS - 3);
    setup(PIECE_I);
    g.y = ROWS - 2;
    CHECK(grounded());
    tetris_step(IN_ROTATE, 0);
    CHECK(g.rot == 1 && g.y == ROWS - 4);
    /* No room at all: nothing changes. */
    setup(PIECE_I);
    g.rot = 1;
    g.x = 2;
    g.y = 8;
    for (int row = 0; row < ROWS; row++) {
        g.board[row] = FULL_ROW & ~(1u << 4);
    }
    tetris_step(IN_ROTATE, 0);
    CHECK(g.rot == 1 && g.x == 2 && g.y == 8);
}

static void test_line_clears(void)
{
    static const uint32_t points[] = {0, 100, 300, 500, 800};
    for (int n = 0; n <= 4; n++) {
        for (unsigned lines_before = 0; lines_before <= 25; lines_before += 25) {
            setup(PIECE_I);
            g.lines = (uint16_t)lines_before;
            uint32_t level_before = level();
            /* Column 4 is open; the rows that must not clear have a second gap. */
            for (int i = 0; i < 4; i++) {
                g.board[ROWS - 1 - i] = (uint16_t)(FULL_ROW & ~(1u << 4) & ~(i < n ? 0u : 1u));
            }
            g.board[ROWS - 5] = 1u << 9;
            g.rot = 1;
            g.x = 2;
            g.y = 0;
            tetris_step(IN_DROP, 0);
            CHECK(!g.over);
            CHECK(g.lines == lines_before + (unsigned)n);
            CHECK(g.score == points[n] * level_before + (ROWS - 4));
            for (int row = 0; row < ROWS; row++) {
                uint32_t want = 0;
                if (row >= ROWS - 4 + n) {
                    want = FULL_ROW & ~1u;
                } else if (row == ROWS - 5 + n) {
                    want = 1u << 9;
                }
                CHECK(g.board[row] == want);
            }
        }
    }
    /* Rows that aren't adjacent. */
    setup(PIECE_I);
    g.board[ROWS - 1] = g.board[ROWS - 3] = FULL_ROW & ~(1u << 4);
    g.board[ROWS - 2] = g.board[ROWS - 4] = 1;
    g.rot = 1;
    g.x = 2;
    tetris_step(IN_DROP, 0);
    CHECK(g.lines == 2 && g.board[ROWS - 1] == 0x11 && g.board[ROWS - 2] == 0x11);
    CHECK(g.board[ROWS - 3] == 0);
    /* Counters stop at the largest value that fits on the screen. */
    setup(PIECE_O);
    g.score = SCORE_MAX - 3;
    g.lines = LINES_MAX;
    tetris_step(IN_DROP, 0);
    CHECK(g.score == SCORE_MAX && g.lines == LINES_MAX);
}

static void test_bag(void)
{
    int first[PIECES] = {0};
    for (uint32_t seed = 0; seed < 7000; seed++) {
        tetris_init(seed);
        unsigned seen = 1u << g.piece | 1u << g.next;
        first[g.piece]++;
        for (int i = 2; i < 70; i++) {
            if (i % PIECES == 0) {
                CHECK(seen == (1u << PIECES) - 1u);
                seen = 0;
            }
            uint8_t piece = draw_piece();
            CHECK(piece < PIECES);
            seen |= 1u << piece;
        }
        CHECK(seen == (1u << PIECES) - 1u);
    }
    for (int i = 0; i < PIECES; i++) {
        CHECK(first[i] > 850 && first[i] < 1150);
    }
}

static void test_timing(void)
{
    setup(PIECE_T);
    CHECK(tetris_step(0, 0) == 800);
    CHECK(tetris_step(0, 300) == 500);
    CHECK(g.y == 0);
    CHECK(tetris_step(0, 499) == 1);
    CHECK(tetris_step(IN_LEFT, 0) == 1); /* moving doesn't delay the fall */
    CHECK(tetris_step(0, 1) == 800 && g.y == 1);
    CHECK(tetris_step(0, 1700) == 700 && g.y == 3); /* two rows, 100 ms left over */
    CHECK(tetris_step(0, UINT32_MAX) == 300 && g.y == 5); /* limited to 2 s */

    /* Fast level: many rows at once; on the ground there is still time to move. */
    setup(PIECE_T);
    g.lines = 500;
    CHECK(tetris_step(0, 0) == 120);
    CHECK(tetris_step(0, 1210) == 110 && g.y == 10);
    CHECK(tetris_step(0, 110 + 7 * 120) == LOCK_MS && g.y == ROWS - 2);
    CHECK(tetris_step(IN_LEFT, 499) == 1);
    /* A late call settles one piece only. A drop pressed until then doesn't hit the next one. */
    CHECK(tetris_step(IN_DROP, 2000) == 120);
    CHECK(g.y <= 0 && g.score == 0 && g.board[ROWS - 1] != 0);

    /* Sliding off a ledge gives a full interval, even if more time than that has passed. */
    setup(PIECE_O);
    g.lines = 500;
    g.board[10] = 1u << 5;
    g.y = 8;
    CHECK(grounded());
    CHECK(tetris_step(0, 400) == 100);
    CHECK(tetris_step(IN_RIGHT, 0) == 100);
    CHECK(tetris_step(IN_RIGHT, 0) == 120 && !grounded());

    for (uint32_t lines = 10, before = 800; lines < 100; lines += 10) {
        setup(PIECE_T);
        g.lines = (uint16_t)lines;
        uint32_t ms = tetris_step(0, 0);
        CHECK(ms < before);
        before = ms;
    }
}

static void test_game_over(void)
{
    setup(PIECE_O);
    g.board[2] = 0x3F0 & ~(1u << 9);
    g.score = 1234;
    CHECK(tetris_step(IN_DROP, 0) == GUARD_MS);
    CHECK(g.over);
    /* Frantic presses are ignored and don't extend the guard time. */
    CHECK(tetris_step(IN_DROP | IN_ROTATE, 0) == GUARD_MS);
    CHECK(tetris_step(IN_DROP, 700) == GUARD_MS - 700);
    CHECK(tetris_step(IN_ROTATE, GUARD_MS - 701) == 1);
    CHECK(g.over && g.score == 1234);
    render(false);
    CHECK(tetris_step(0, 1) == UINT32_MAX);
    CHECK(render(false) == 14); /* the two lines of text */
    CHECK(tetris_step(0, UINT32_MAX) == UINT32_MAX);
    CHECK(tetris_step(IN_LEFT | IN_RIGHT, 5) == UINT32_MAX);
    CHECK(render(false) == 0);

    for (int i = 0; i < 2; i++) {
        end_game();
        /* The press that restarts the game doesn't move the first piece. */
        CHECK(tetris_step(i ? IN_ROTATE : IN_DROP, 60000) == 800);
        CHECK(!g.over && g.score == 0 && g.lines == 0 && g.rot == 0 && g.y <= 0);
        for (int row = 0; row < ROWS; row++) {
            CHECK(g.board[row] == 0);
        }
    }

    /* A piece that settles partly above the board ends the game. */
    setup(PIECE_I);
    g.rot = 1;
    g.x = 2;
    g.y = -2;
    g.board[2] = 1u << 4;
    CHECK(tetris_step(0, 800) == GUARD_MS && g.over);
}

/* Chooses the lowest landing position with the fewest new holes, so that games last. */
static uint32_t player_input(void)
{
    static uint32_t planned_for; /* the generator state, which changes with every piece */
    static int want_rot, want_x;
    if (g.rng != planned_for) {
        int best = -100000;
        planned_for = g.rng;
        for (int rot = 0; rot < 4; rot++) {
            for (int x = -2; x < COLS; x++) {
                int y = g.y;
                if (!fits(rot, x, y)) {
                    continue;
                }
                while (fits(rot, x, y + 1)) {
                    y++;
                }
                int value = 0;
                for (int i = 0; i < 16; i++) {
                    if ((shapes[g.piece][rot] >> i) & 1) {
                        int cx = x + i % 4, cy = y + i / 4;
                        value += cy;
                        bool own = i < 12 && ((shapes[g.piece][rot] >> (i + 4)) & 1);
                        for (int d = cy + 1; !own && d < ROWS && !((g.board[d] >> cx) & 1); d++) {
                            value -= 12;
                        }
                    }
                }
                if (value > best) {
                    best = value;
                    want_rot = rot;
                    want_x = x;
                }
            }
        }
    }
    if (g.piece != PIECE_O && g.rot != want_rot) {
        return IN_ROTATE;
    }
    return (g.x < want_x) ? IN_RIGHT : (g.x > want_x) ? IN_LEFT : 0;
}

static void test_random_play(void)
{
    size_t fall_lines = 0, falls = 0, games = 0;
    unsigned most_lines = 0;
    tetris_init(42);
    render(true);
    uint32_t wait = tetris_step(0, 0);
    for (int i = 0; i < 100000; i++) {
        uint32_t inputs = 0, dt = 0;
        /* Long phases of sensible play, to clear lines, and short ones with anything at all. */
        uint32_t choice = 1 + rnd(7);
        if (i % 5000 < 500 || rnd(100) == 0) {
            choice = 0;
        }
        switch (choice) {
        case 0: /* anything */
            inputs = rnd(16);
            dt = rnd(3000);
            break;
        case 1: /* early wake-up: nothing may change */
            if (wait > 1) {
                render(false);
                uint32_t early = rnd(wait < 5000 ? wait : 5000);
                uint32_t rest = tetris_step(0, early);
                CHECK(render(false) == 0);
                CHECK(wait == UINT32_MAX ? rest == UINT32_MAX : rest == wait - early);
                wait = rest;
            }
            break;
        case 2:
        case 3: /* on time without input: something must change */
            dt = wait;
            break;
        default:
            inputs = player_input();
            dt = rnd(100);
            break;
        }

        bool on_time = inputs == 0 && dt == wait && wait != UINT32_MAX;
        bool was_over = g.over;
        uint8_t next = g.next, y = (uint8_t)g.y;
        wait = tetris_step(inputs, dt);
        CHECK(wait >= 1 && (wait == UINT32_MAX || wait <= GUARD_MS));
        CHECK(wait != UINT32_MAX || g.over);
        games += was_over && !g.over;
        most_lines = g.lines > most_lines ? g.lines : most_lines;
        if (!g.over) {
            CHECK(fits(g.rot, g.x, g.y));
        }

        if (rnd(4) == 0) {
            continue; /* several steps per update */
        }
        size_t lines = render(false);
        if (on_time && !was_over && !g.over && next == g.next && (uint8_t)g.y == (uint8_t)(y + 1)) {
            CHECK(lines > 0);
        }

        /* The display must now show what a complete update would. */
        uint8_t shown[SCREEN][16];
        memcpy(shown, lcd, sizeof shown);
        CHECK(memcmp(sent, lcd, sizeof sent) == 0);
        render(true);
        CHECK(memcmp(shown, lcd, sizeof shown) == 0);
        CHECK(render(false) == 0);
    }

    /* Cost of a fall: every step rendered, no input except for the plan. */
    tetris_init(7);
    render(true);
    for (int i = 0; i < 20000; i++) {
        uint32_t inputs = g.over ? IN_DROP : player_input();
        wait = tetris_step(inputs, g.over ? GUARD_MS : 0);
        render(false);
        int y = g.y;
        uint8_t next = g.next;
        bool falling = !g.over && !grounded();
        tetris_step(0, wait);
        size_t lines = render(false);
        if (falling) {
            CHECK(g.y == y + 1 && next == g.next && lines > 0);
            fall_lines += lines;
            falls++;
        }
    }
    printf("random play: %zu games, best %u lines; %.1f changed lines per fall (%zu falls)\n", games,
           most_lines, (double)fall_lines / (double)falls, falls);
    CHECK(games > 10 && most_lines >= 10);
}

int main(void)
{
    test_first_render();
    test_rotation();
    test_movement();
    test_kicks();
    test_line_clears();
    test_bag();
    test_timing();
    test_game_over();
    test_random_play();
    puts("all passed");
    return 0;
}
