/* Saves typical screens as PBM files: tetris_screenshots <directory> */
#include <stdio.h>

#include "../src/games/tetris.c"

static void save(const char *dir, const char *name)
{
    static uint8_t out[TETRIS_RENDER_MAX];
    char path[1024];
    snprintf(path, sizeof path, "%s/%s.pbm", dir, name);
    FILE *file = fopen(path, "w");
    if (file == NULL) {
        perror(path);
        return;
    }
    tetris_render(out, true);
    fprintf(file, "P1\n%d %d\n", SCREEN, SCREEN);
    for (int y = 0; y < SCREEN; y++) {
        for (int x = 0; x < SCREEN; x++) {
            fputs((out[2 + 18 * y + x / 8] >> (x % 8)) & 1 ? "0 " : "1 ", file);
        }
        fputc('\n', file);
    }
    fclose(file);
}

int main(int argc, char **argv)
{
    static const uint16_t stack[] = {0x010, 0x03B, 0x33F, 0x3BF, 0x3FE, 0x1FF, 0x3FE, 0x3EF};
    const char *dir = (argc > 1) ? argv[1] : ".";

    tetris_init(3);
    save(dir, "start");

    memcpy(&g.board[ROWS - 8], stack, sizeof stack);
    g.piece = PIECE_T;
    g.rot = 1;
    g.y = 6;
    g.next = PIECE_L;
    g.score = 24680;
    g.lines = 37;
    save(dir, "playing");

    for (uint8_t i = 0; i < PIECES; i++) {
        char name[] = "next0";
        name[4] = (char)('0' + i);
        g.next = i;
        save(dir, name);
    }

    g.score = 135790;
    g.lines = 128;
    for (int row = 2; row < ROWS - 8; row++) {
        g.board[row] = (uint16_t)(FULL_ROW & ~(1u << (row * 7 % COLS)) & ~(3u << (row * 3 % COLS)));
    }
    end_game();
    save(dir, "game_over_guard");
    tetris_step(0, GUARD_MS);
    save(dir, "game_over");
    return 0;
}
