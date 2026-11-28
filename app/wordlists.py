"""Answer words for the word-guessing game, per world. Answers come ONLY from these lists.

Rules (enforced by tests): 4-7 letters, a-z only, no duplicates within a world, guessable
everyday-ish words. Guesses may be any real English word (app/data/words.txt, the public-domain
ENABLE list) of the right length; themed words missing from ENABLE are allowed automatically.
"""

ANSWERS: dict[str, str] = {
    "scifi": """
        alien android asteroid astral beacon blaster cosmos comet crater cyborg droid eclipse
        engine fusion galaxy gravity hangar helmet hologram hyper laser launch lunar matrix meteor
        module neutron nebula nova orbit oxygen phaser photon planet plasma portal probe proton
        pulsar quasar radar radio reactor robot rocket rover saturn sensor shield signal sonic
        space stellar sunspot thrust titan tractor turbine vacuum vector visor warp xenon
        zenith beam cargo clone cosmic deck dock flux hull ion jetpack mars moon pilot pod ray
        solar star suit
    """,
    "pirate": """
        anchor ahoy bandana barrel booty bounty brig buccaneer cannon captain chest compass coral
        corsair cove crew crows cutlass deck doubloon flag galleon gold grog gunner harbor helm
        hook island jewels jolly kraken lagoon loot map mast mutiny parrot pearl pegleg pistol
        plank plunder port powder quay raider reef rigging rope rudder rum sabre sail sailor
        schooner scurvy seadog shanty ship shore skull sloop spyglass stern storm sword tide
        treasure voyage wave wreck yarn bosun cargo coin dagger eyepatch hull keel knot oar
        pirate rogue swab
    """,
    "victorian": """
        bonnet bustle butler cabbie candle carriage chimney cobble corset cravat curtsy duchess
        duke empire etiquette fob gaslamp gentry glove gown hansom hearth inkwell lace lady
        letter locket lord manor monocle novel opera orphan parasol parlour piano pocket postage
        queen regent riddle salon scandal servant shawl smog soiree steam street suitor
        tailcoat teapot teacup telegram theatre topcoat tophat urchin velvet waltz workhouse
        brass cane chapel crinoline dance diary engine frock maid mill penny pipe quill river
        sherry silk tweed watch widow
    """,
    "fantasy": """
        amulet arrow axe banner bard castle cavern centaur charm cloak crown crystal dagger
        dragon druid dungeon dwarf elf elven elixir enchant fairy forge giant goblin golem
        griffin guild hobbit hydra jester keep kingdom knight lance legend mage magic manor
        mead goblet moat ogre oracle orc paladin phoenix pixie portal potion prince prophecy
        quest raven realm relic rune sage scroll shield sorcery spell squire staff sword tavern
        throne tower troll unicorn valor wand warlock wizard wyvern armour bow elves fable gem
        grail helm horn king queen ring tome
    """,
    "caveman": """
        antler arrow axe bison bone boulder cave charcoal clan club cook ember feast fire
        flint fur grunt hearth hide hunt hut ice lava mammoth meat moss nest ochre paint pebble
        rock root sabre skull sling smoke spear stew stick stone sun tooth tribe tusk wolf wood
        berry cliff drum elder fish forage grass herd horn leaf moon rain river seed shell
        skin snow storm torch track tree tribal valley wheel wild cavern earth flame gather
        grub nut
    """,
    "romcom": """
        adore amour angel beau blush bouquet bride candle cherub chocolate cocoa cozy crush
        cuddle cupid cute darling date dimple dinner dream embrace engage fancy flirt flowers
        giggle glance groom heart honey hug kiss locket love lover lovely marry match meet
        moonlit picnic poem promise propose romance rose roses serenade smitten smooch spark
        sparkle sugar sunset swoon sweet tango tender valentine vows waltz wedding wink wooing
        affair amore bae bliss charm cherish devoted elope flame glow paris peach pucker ring
        sonnet tryst
    """,
}


def answers(theme: str) -> list[str]:
    """Cleaned answer list for a world: 4-7 letters a-z, de-duplicated, order kept."""
    words = ANSWERS.get(theme, "").split() if isinstance(ANSWERS.get(theme), str) else []
    return list(dict.fromkeys(w.lower() for w in words if w.isalpha() and w.isascii() and 4 <= len(w) <= 7))
