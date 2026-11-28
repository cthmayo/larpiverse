"""Theme definitions. Add a theme by adding one entry to THEMES.

`style` is fed to the LLM as the style guide for that world.
"""

THEMES: dict[str, dict[str, str]] = {
    "scifi": {
        "name": "Sci-Fi",
        "emoji": "🚀",
        "style": (
            "A far-future spacefaring civilisation. Starships, androids, plasma, "
            "orbital stations, AI companions, galactic credits. Names become "
            "futuristic (designations, alien-sounding names). Places become planets, "
            "sectors, space stations. Tone: crisp, techy, a little jargon-heavy."
        ),
    },
    "pirate": {
        "name": "Pirate",
        "emoji": "🏴‍☠️",
        "style": (
            "The Golden Age of Piracy. Ships, crews, rum, doubloons, the open sea, "
            "ports and taverns. Heavy pirate dialect ('arr', 'ye', 'me hearties'). "
            "Names become pirate names (e.g. 'One-Eyed Bob'). Places become islands, "
            "ports, coves."
        ),
    },
    "victorian": {
        "name": "Victorian",
        "emoji": "🎩",
        "style": (
            "Victorian-era England, 1850s-1890s. Formal, florid, excessively polite "
            "prose. Gas lamps, steam trains, telegrams, parlours, top hats, letters. "
            "Names become period-appropriate with titles (e.g. 'Mr Robert Ashworth'). "
            "Modern technology becomes its Victorian analogue."
        ),
    },
    "fantasy": {
        "name": "High Fantasy",
        "emoji": "🐉",
        "style": (
            "An epic high-fantasy realm. Elves, dwarves, wizards, dragons, kingdoms, "
            "quests, enchanted artefacts. Archaic, grandiose phrasing. Names become "
            "fantasy names with epithets. Places become realms, keeps, forests. "
            "Technology becomes magic."
        ),
    },
    "caveman": {
        "name": "Caveman",
        "emoji": "🦴",
        "style": (
            "Stone Age cave people. Very simple broken grammar, short words, talk "
            "about self in third person sometimes ('Grok want food'). Fire, rocks, "
            "mammoths, caves, clubs, berries, tribe. Names become short grunty names "
            "(e.g. 'Bob' -> 'Bok'). Complex ideas get simplified but keep the meaning."
        ),
    },
}

DEFAULT_THEME = "fantasy"


def is_valid(theme: str) -> bool:
    return theme in THEMES
