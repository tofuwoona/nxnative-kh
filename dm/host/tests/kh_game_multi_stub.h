#pragma once
#include <stdlib.h>
// The host's multi-program game_profile.h gets dm_game_cur from main.c; isolated
// unit tests do not link main.c. Select a program explicitly for each test run.
#ifdef DM_GAME_MULTI
const dm_game_t *dm_game_cur(void) {
    const char *env = getenv("DM_PROGRAM");
    int program = env && *env ? atoi(env) : 0;
    for (size_t i = 0; i < sizeof dm_games / sizeof dm_games[0]; ++i)
        if (dm_games[i].program == program) return &dm_games[i];
    abort();
}
#endif
