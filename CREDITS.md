# Credits

## Background art (public domain, via Wikimedia Commons)
- **Pirate**: `app/static/themes/pirate-sea.jpg`. *Ships in a Storm* (1860) by Ivan Aivazovsky. Public domain.
  https://commons.wikimedia.org/wiki/File:Ivan_Constantinovich_Aivazovsky_-_Ships_in_a_Storm.JPG
- **Victorian**: `app/static/themes/victorian-hall.jpg`. *Hatfield House, Hertfordshire: The Hall* by Joseph Nash, from *The Mansions of England in the Olden Time* (1906 edition). Public domain. Cropped from the page scan.
  https://commons.wikimedia.org/wiki/File:The_mansions_of_England_in_the_olden_time_1906_(149055051).jpg

Both were resized and recompressed. The app also blurs and tints them.

All other textures (parchment, stone, star field, mountains, compass rose) are original inline SVG/CSS.

## Fonts (Google Fonts, SIL Open Font License)
VT323, Share Tech Mono, Pirata One, Kalam, IM Fell English (and SC), EB Garamond, Cinzel, Cinzel Decorative, Rubik, Rubik Dirt, Pacifico, Nunito.

## Word list
- `app/data/words.txt`: the **ENABLE** word list (Enhanced North American Benchmark Lexicon), which is in the public domain, filtered to 4–7 letter words. Source: https://github.com/dolph/dictionary (enable1.txt). It's used only to check that guesses are real words. Answers come from the hand-picked themed lists in `app/wordlists.py`.

## -illion game
- The game mechanic (name the rarest correct answer; Common → One-in-a-million tiers) is inspired by **Krillion**. Names, prompts, answer lists and artwork here are our own; prompts and starting rarities in `app/illion_data.py` were written for this project.

## Badge icons
- Shop badge icons in `app/static/badges/` are from **game-icons.net** (https://game-icons.net, repo github.com/game-icons/icons), licensed **CC BY 3.0** (https://creativecommons.org/licenses/by/3.0/). Authors: **Lorc** (parrot-head, treasure-map, ray-gun, ringed-planet, black-hole-bolas, top-hat, teapot, bubbling-flask, broadsword, wizard-staff, dragon-head, campfire, rose, lips), **Delapouite** (pirate-flag, kraken-tentacle, robot-helmet, steam-locomotive, bone-mace, mammoth, caveman, love-letter, diamond-ring), **Skoll** (pocket-watch). Modified: background square removed, recoloured via CSS.
