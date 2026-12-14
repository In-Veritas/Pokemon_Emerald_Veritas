// Build on the host with cc -O2 tests/compare_boot.c -lmgba -o /tmp/compare_boot
// No save files are loaded. Both cores receive the same clock and buttons.
#include <mgba/core/core.h>
#include <stdio.h>
#include <stdlib.h>

#define PIXELS (240 * 160)
#define FRAMES 1800

static color_t screens[2][PIXELS];

int main(int argc, char **argv)
{
    struct mCore *cores[2];
    unsigned nonuniformFrames = 0;
    int result = EXIT_SUCCESS;

    if (argc != 3)
    {
        fprintf(stderr, "Usage: %s reference.gba revised.gba\n", argv[0]);
        return EXIT_FAILURE;
    }
    for (int i = 0; i < 2; ++i)
    {
        struct mCore *core = mCoreFind(argv[i + 1]);
        if (!core || !core->init(core))
            return EXIT_FAILURE;
        cores[i] = core;
        mCoreInitConfig(core, "veritas-test");
        core->setVideoBuffer(core, screens[i], 240);
        core->rtc.override = RTC_FIXED;
        core->rtc.value = 1767358912000LL;
        if (!mCoreLoadFile(core, argv[i + 1]))
            return EXIT_FAILURE;
        core->reset(core);
    }

    for (int frame = 0; frame < FRAMES; ++frame)
    {
        unsigned keys = (frame >= 450 && frame % 40 < 3) ? 1 : 0;
        for (int i = 0; i < 2; ++i)
        {
            cores[i]->setKeys(cores[i], keys);
            cores[i]->runFrame(cores[i]);
        }
        // mGBA may use the top byte for internal state. Compare displayed RGB only.
        for (int p = 0; p < PIXELS; ++p)
        {
            if ((screens[0][p] ^ screens[1][p]) & (M_COLOR_RED | M_COLOR_GREEN | M_COLOR_BLUE))
            {
                fprintf(stderr, "RGB mismatch at frame %d, x=%d, y=%d\n", frame, p % 240, p / 240);
                result = EXIT_FAILURE;
                break;
            }
        }
        if (result != EXIT_SUCCESS)
            break;
        if ((screens[0][0] ^ screens[0][PIXELS / 2 + 120]) & (M_COLOR_RED | M_COLOR_GREEN | M_COLOR_BLUE))
            nonuniformFrames++;
    }
    for (int i = 0; i < 2; ++i)
    {
        mCoreConfigDeinit(&cores[i]->config);
        cores[i]->deinit(cores[i]);
    }
    if (!nonuniformFrames)
    {
        fprintf(stderr, "No screen content detected\n");
        return EXIT_FAILURE;
    }
    if (result == EXIT_SUCCESS)
        fprintf(stderr, "%d matching RGB frames\n", FRAMES);
    return result;
}
