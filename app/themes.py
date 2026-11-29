"""Theme definitions. Add a theme by adding one entry to THEMES.

`style` is fed to the LLM as the style guide for that world.
`fonts` is the Google Fonts css2 query for that world's look (see app/static/skins.css).
Themed UI words live in app/ui_strings.py. `reel_queries` are YouTube search terms for that world's Reels.
"""

THEMES: dict[str, dict[str, str]] = {
    "scifi": {
        "coin_name": "credits",
        "coin_icon": "💠",
        "reel_queries": ['retro sci-fi', 'space station tour', 'cyberpunk city', 'spaceship cockpit', 'astronaut life in space', 'sci-fi short film', 'robot dance'],
        "inbox_icon": "📡",
        "fonts": "family=VT323&family=Share+Tech+Mono",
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
        "coin_name": "doubloons",
        "coin_icon": "🪙",
        "reel_queries": ['sea shanty', 'pirate shanty', 'tall ship sailing storm', 'pirate cosplay', 'ship in rough seas', 'treasure hunt', 'pirate ship tour'],
        "inbox_icon": "🦜",
        "fonts": "family=Pirata+One&family=Kalam:wght@400;700",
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
        "coin_name": "shillings",
        "coin_icon": "💷",
        "reel_queries": ['victorian era', 'steampunk', 'victorian ballroom dance', 'victorian history', 'victorian costume', 'gaslight london history', 'regency era dance'],
        "inbox_icon": "✉️",
        "fonts": "family=IM+Fell+English+SC&family=IM+Fell+English:ital@0;1&family=EB+Garamond:ital,wght@0,400;0,600;1,400",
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
        "coin_name": "gold crowns",
        "coin_icon": "👑",
        "reel_queries": ['medieval fantasy', 'dragon animation', 'renaissance faire', 'castle tour', 'medieval music', 'sword fighting', 'knight in armour'],
        "inbox_icon": "🐦‍⬛",
        "fonts": "family=Cinzel+Decorative:wght@700&family=Cinzel:wght@500;700&family=EB+Garamond:ital,wght@0,400;0,600;1,400",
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
        "coin_name": "shiny rocks",
        "coin_icon": "💎",
        "reel_queries": ['stone age', 'primitive skills', 'primitive technology', 'mammoth', 'flintknapping', 'cave paintings', 'making fire primitive'],
        "inbox_icon": "🥁",
        "fonts": "family=Rubik+Dirt&family=Rubik:wght@500;700",
        "name": "Caveman",
        "emoji": "🦴",
        "style": (
            "Stone Age cave people. Very simple broken grammar, short words, talk "
            "about self in third person sometimes ('Grok want food'). Fire, rocks, "
            "mammoths, caves, clubs, berries, tribe. Names become short grunty names "
            "(e.g. 'Bob' -> 'Bok'). Complex ideas get simplified but keep the meaning."
        ),
    },
    "romcom": {
        "coin_name": "kisses",
        "coin_icon": "💋",
        "reel_queries": ['romantic comedy scene', 'cute couple', 'meet cute', 'surprise proposal', 'rom com', 'first date funny', 'wholesome couple'],
        "inbox_icon": "💌",
        "fonts": "family=Pacifico&family=Nunito:wght@400;600;800",
        "name": "Rom-Com",
        "emoji": "💘",
        "style": (
            "A cheesy romantic comedy. Everything is lightly flirtatious, swoony and a bit awkward: "
            "meet-cutes, blushing, butterflies, dramatic pauses, 'wait, is this a date?' energy, "
            "harmless double meanings that get flustered and walked back, pet names, and the "
            "occasional ❤️/😘/😳/💕 emoji. Comedy first: clumsy, over-the-top and self-aware, like "
            "the narrator of a rom-com. Names become rom-com leads (e.g. 'Bob' -> 'Bob, the "
            "charming barista with the dimples'). Places become romantic settings. Keep it PG and "
            "wholesome: no sexual content, nothing explicit, nothing pushy, possessive or creepy. "
            "If the original is serious, sad or angry, keep that meaning and tone clearly, and only "
            "add a gentle romantic flavour."
        ),
    },
}

DEFAULT_THEME = "fantasy"


def is_valid(theme: str) -> bool:
    return theme in THEMES


def fonts_url(keys) -> str:
    """Google Fonts stylesheet URL for the given theme keys."""
    return "https://fonts.googleapis.com/css2?" + "&".join(THEMES[k]["fonts"] for k in keys) + "&display=swap"


# -illion game: the mascot that travels further the more points you score, which way it goes,
# and what the score is "measured" in.
_ILLION = {
    "pirate":    ("🐙", "down",  "fathoms deep"),
    "scifi":     ("🚀", "up",    "light-years out"),
    "victorian": ("🎈", "up",    "feet aloft"),
    "fantasy":   ("🐉", "right", "leagues flown"),
    "caveman":   ("🦣", "down",  "steps into cave"),
    "romcom":    ("💘", "up",    "butterflies"),
}
for _k, (_m, _d, _u) in _ILLION.items():
    THEMES[_k].update(illion_mascot=_m, illion_dir=_d, illion_unit=_u)


# Profile photos: how each world restyles a person (app/avatars.py). Keep it about the PORTRAIT;
# likeness/safety instructions are added in avatars.prompt_for().
_PORTRAIT = {
    "pirate": "a weathered Golden Age pirate captain, tricorn hat, salt-stained coat, ship's cabin lit by a lantern, "
              "painterly oil-portrait style",
    "scifi": "a starship officer in a sleek uniform with subtle glowing green interface lights, a starfield behind, "
             "cinematic science-fiction concept-art style",
    "victorian": "a formal Victorian studio portrait, period clothing (high collar, waistcoat or lace), sepia-toned "
                 "oil painting in a gilt-framed parlour",
    "fantasy": "a high-fantasy adventurer with an elven cloak and a hint of magic light, ancient forest behind, "
               "epic illustrated fantasy-book cover style",
    "caveman": "a friendly Stone Age cave dweller wearing fur, a cave with a campfire and cave paintings behind, "
               "warm earthy painted style",
    "romcom": "the charming lead of a romantic comedy, soft golden-hour light, pastel pink tones, floating hearts "
              "bokeh, glossy movie-poster style",
}
for _k, _v in _PORTRAIT.items():
    THEMES[_k]["portrait_style"] = _v


# Post images: the world a picture is re-imagined into (app/postimages.py). Keep it about the SETTING
# and art style; composition/safety instructions are added in postimages.prompt_for().
_SCENE = {
    "pirate": "the Golden Age of Piracy: tall ships, harbours, taverns, sea charts and candlelight, as a painterly "
              "18th-century oil painting",
    "scifi": "a far-future starship and alien-planet setting with sleek technology and glowing green interface "
             "lights, as cinematic science-fiction concept art",
    "victorian": "Victorian Britain: gaslit streets, steam engines, parlours and period dress, as a sepia-toned "
                 "19th-century oil painting or engraving",
    "fantasy": "a high-fantasy realm of castles, ancient forests, magic and mythical creatures, as an epic "
               "illustrated fantasy-book painting",
    "caveman": "the Stone Age: caves, campfires, mammoths, furs and stone tools, as a warm earthy painting with a "
               "hint of cave-painting style",
    "romcom": "a romantic-comedy film: golden-hour light, pastel pinks, cosy cafes and floating hearts, as a glossy "
              "movie still",
}
for _k, _v in _SCENE.items():
    THEMES[_k]["scene_style"] = _v
