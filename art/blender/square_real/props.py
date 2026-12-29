"""The engine leaves these nodes out of its static sky visibility measurement."""

FURNITURE = {
    "drum",
    "stool_etebom",
    "stool_nkoyo",
    "stool_guest",
    "stool_low",
    *(f"basket_{i}" for i in range(1, 5)),
    *(f"pot_{i}" for i in range(1, 4)),
}
PROPS = FURNITURE | {
    "broom",
    "hanging_gourd",
    "drum_beater",
    "seed_board",
    "path_palm_fruit",
    "far_palm_fruit",
    "west_palm_fruit",
    "litter_west",
    "litter_step",
    "litter_root",
    "litter_open",
    *(f"loose_branch_{i}" for i in range(1, 4)),
    *(f"windfall_{i:02d}" for i in range(1, 13)),
}
SEEDS = {"the_seed" if n == 12 else f"seed_{n:02d}" for n in range(1, 49)}
MOVABLE = PROPS | SEEDS
