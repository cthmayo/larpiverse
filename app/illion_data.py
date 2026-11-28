"""Prompts + curated answers for the -illion game (Rockillion, Piratillion, …), per world.

Format: PROMPTS[theme] = [(prompt_id, prompt_text, answers), ...]
answers = "Canonical=alias=alias#t, Canonical#t, ..."  where t is the STARTING rarity tier:
  c = common (10)  u = uncommon (30)  r = rare (60)  d = deep cut (85)  o = one in an -illion (100)
Starting tiers are my estimates; once a prompt has enough plays, real player frequency takes over.
Answers not listed here are judged by the AI and, if correct, added automatically.
"""

PROMPTS: dict[str, list[tuple[str, str, str]]] = {
    "pirate": [
        ("p_ship", "Name a famous pirate ship (real or fictional)",
         "Black Pearl#c, Jolly Roger#c, Flying Dutchman#c, Queen Anne's Revenge#u, Revenge#u, Golden Hind#u, "
         "Adventure Galley#r, Whydah=Whydah Gally#r, Hispaniola#r, Walrus#r, Going Merry#r, Thousand Sunny#r, "
         "Royal Fortune#d, Fancy#d, Ranger#d, Happy Delivery#o, Rising Sun#o"),
        ("p_pirate", "Name a pirate (real or fictional)",
         "Blackbeard=Edward Teach#c, Captain Hook=Hook#c, Jack Sparrow=Captain Jack Sparrow#c, Long John Silver#u, "
         "Anne Bonny#u, Henry Morgan=Captain Morgan#u, William Kidd=Captain Kidd#u, Hector Barbossa=Barbossa#u, "
         "Francis Drake=Sir Francis Drake#u, Mary Read#r, Calico Jack=Jack Rackham#r, Bartholomew Roberts=Black Bart#r, "
         "Stede Bonnet#r, Monkey D. Luffy=Luffy#r, Redbeard#r, Ching Shih=Zheng Yi Sao#d, Grace O'Malley#d, "
         "Henry Every=Henry Avery#d, Samuel Bellamy=Black Sam Bellamy#d, Charles Vane#d, Captain Pugwash=Pugwash#d, "
         "Edward Low#o, Benjamin Hornigold#o"),
        ("p_knot", "Name a sailing knot",
         "Bowline#c, Reef knot=Square knot#c, Figure eight=Figure-eight knot#c, Overhand knot#c, Slip knot#c, "
         "Clove hitch#u, Sheet bend#u, Cleat hitch#u, Half hitch#u, Round turn and two half hitches#r, Rolling hitch#r, "
         "Sheepshank#r, Timber hitch#r, Trucker's hitch#d, Monkey's fist#d, Anchor bend=Fisherman's bend#d, "
         "Carrick bend#d, Constrictor knot#d, Turk's head#o, Highwayman's hitch#o"),
        ("p_sea", "Name a sea or ocean",
         "Atlantic=Atlantic Ocean#c, Pacific=Pacific Ocean#c, Indian Ocean#c, Mediterranean=Mediterranean Sea#c, "
         "Caribbean=Caribbean Sea#c, Arctic Ocean#u, North Sea#u, Red Sea#u, Black Sea#u, Baltic Sea#u, Irish Sea#u, "
         "Southern Ocean#r, Caspian Sea#r, Coral Sea#r, Tasman Sea#r, Arabian Sea#r, Aegean Sea#r, Adriatic Sea#r, "
         "Bering Sea#r, Sea of Japan#r, Sargasso Sea#d, Ross Sea#d, Celtic Sea#d, Labrador Sea#d, Weddell Sea#o, Sulu Sea#o"),
        ("p_creature", "Name a sea creature",
         "Shark#c, Whale#c, Dolphin#c, Octopus#c, Jellyfish#c, Crab#c, Starfish#c, Squid#u, Lobster#u, Seahorse#u, "
         "Sea turtle=Turtle#u, Orca=Killer whale#u, Swordfish#r, Manta ray#r, Narwhal#r, Barracuda#r, Moray eel#r, "
         "Hammerhead shark=Hammerhead#r, Sea urchin#r, Pufferfish#r, Anglerfish#d, Blobfish#d, Sea cucumber#d, "
         "Cuttlefish#d, Mantis shrimp#d, Krill#d, Nudibranch#o, Coelacanth#o"),
        ("p_treasure", "Name a treasure or precious thing",
         "Gold#c, Silver#c, Diamond#c, Pearl#c, Jewels#c, Coins#c, Ruby#u, Emerald#u, Sapphire#u, Doubloon#u, Crown#u, "
         "Platinum#u, Piece of eight=Pieces of eight#r, Chalice#r, Amethyst#r, Opal#r, Jade#r, Topaz#d, Ivory#d, "
         "Spices#d, Silk#d, Amber#d, Garnet#d, Lapis lazuli#o, Ambergris#o, Tanzanite#o"),
        ("p_island", "Name an island",
         "Jamaica#c, Cuba#c, Hawaii#c, Iceland#c, Ireland#c, Tortuga#u, Barbados#u, Madagascar#u, Sicily#u, Crete#u, "
         "Bermuda#u, Treasure Island#u, Isle of Man#u, Sardinia#u, New Providence=Nassau#r, Hispaniola#r, Skull Island#r, "
         "Tasmania#r, Borneo#r, Sumatra#r, Galapagos#r, Easter Island#r, St Helena=Saint Helena#d, Pitcairn#d, "
         "Svalbard#d, Isla de Muerta#d, Tristan da Cunha#o, Socotra#o"),
        ("p_shippart", "Name a part of a ship",
         "Mast#c, Sail#c, Deck#c, Hull#c, Bow#c, Stern#c, Anchor#c, Plank#c, Rudder#u, Keel#u, Helm#u, Crow's nest#u, "
         "Galley#u, Hold#u, Porthole#u, Poop deck#u, Brig#u, Bowsprit#r, Figurehead#r, Capstan#r, Forecastle#r, Bilge#r, "
         "Yardarm#r, Quarterdeck#r, Jib#r, Gunwale#d, Transom#d, Davit#d, Mizzenmast#d, Binnacle#o, Spanker#o, Hawsehole#o"),
        ("p_weapon", "Name a pirate weapon",
         "Cutlass#c, Pistol#c, Cannon#c, Sword#c, Knife#c, Dagger#u, Musket#u, Flintlock#u, Sabre#u, Hook#u, "
         "Blunderbuss#r, Boarding axe#r, Grappling hook#r, Rapier#r, Pike#r, Dirk#d, Grenade#d, Chain shot#d, "
         "Swivel gun#d, Grapeshot#d, Belaying pin#o, Marlinspike#o, Stinkpot#o"),
        ("p_galley", "Name something a sailor might eat or drink",
         "Rum#c, Water#c, Fish#c, Beer#c, Grog#u, Hardtack=Ship's biscuit#u, Ale#u, Lime#u, Biscuits#u, Wine#u, "
         "Coconut#u, Bananas#u, Salt pork#r, Lemon#r, Turtle#r, Salt beef=Salted beef#r, Cheese#r, Porridge#r, "
         "Sauerkraut#d, Weevils#d, Pickled herring#d, Lobscouse#o, Plum duff#o, Burgoo#o"),
        ("p_slang", "Name a piece of pirate slang",
         "Ahoy#c, Arr#c, Matey#c, Booty#c, Aye#c, Shiver me timbers#u, Landlubber#u, Scallywag#u, Walk the plank#u, "
         "Yo ho ho#u, Yarr#u, Jolly Roger#u, Buccaneer#u, Avast#r, Davy Jones' locker=Davy Jones#r, Blimey#r, Swab#r, "
         "Me hearties#r, Savvy#r, Scurvy dog#r, Belay#d, Bilge rat#d, Black spot#d, Hornswaggle#o"),
        ("p_port", "Name a famous port or harbour",
         "London#c, New York#c, Port Royal#u, Nassau#u, Tortuga#u, Plymouth#u, Bristol#u, Liverpool#u, Southampton#u, "
         "Portsmouth#u, Rotterdam#u, Hamburg#u, Singapore#u, Hong Kong#u, Shanghai#u, Sydney#u, Boston#u, Havana#u, "
         "Venice#u, Dover#u, Cartagena#r, Panama#r, Marseille#r, Lisbon#r, Antwerp#r, Charleston#r, Valparaiso#d, "
         "Mombasa#d, Zanzibar#d, Portobelo=Porto Bello#d, Santo Domingo#d"),
    ],
    "scifi": [
        ("s_planet", "Name a planet in our solar system",
         "Earth#c, Mars#c, Jupiter#c, Saturn#c, Mercury#u, Venus#u, Uranus#u, Neptune#u, Pluto#r"),
        ("s_moon", "Name a moon in our solar system",
         "The Moon=Moon=Luna#c, Europa#u, Titan#u, Ganymede#u, Io#u, Callisto#r, Phobos#r, Deimos#r, Enceladus#r, "
         "Triton#r, Charon#d, Miranda#d, Oberon#d, Titania#d, Mimas#d, Rhea#d, Ariel#d, Iapetus#o, Dione#o, Hyperion#o, "
         "Umbriel#o, Nereid#o, Tethys#o, Proteus#o"),
        ("s_ship", "Name a famous fictional spaceship",
         "Enterprise=USS Enterprise#c, Millennium Falcon#c, TARDIS#c, Death Star#u, Star Destroyer#u, X-wing#u, "
         "Serenity#r, Battlestar Galactica=Galactica#r, Nostromo#r, Red Dwarf#r, Voyager#r, Discovery One#d, "
         "Heart of Gold#d, Rocinante#d, Normandy#d, Planet Express ship#d, Event Horizon#d, Defiant#d, Slave I#d, "
         "Bebop#d, Sulaco#d, Prometheus#d, Thunderbird 3#o, Liberator#o, Moya#o"),
        ("s_mission", "Name a real space mission or spacecraft",
         "Apollo 11=Apollo#c, Hubble=Hubble Space Telescope#c, International Space Station=ISS#c, Voyager#u, Sputnik#u, "
         "Curiosity#u, Perseverance#u, James Webb=James Webb Space Telescope=JWST#u, Challenger#u, Columbia#u, "
         "Opportunity#u, Cassini#r, New Horizons#r, Juno#r, Rosetta#r, Galileo#r, Pioneer#r, Vostok#r, Gemini#r, "
         "Skylab#r, Mir#r, Spirit#r, Kepler#r, Philae#d, Huygens#d, Chandrayaan#d, Hayabusa#d, Gaia#d, "
         "Parker Solar Probe#d, Venera#o, Luna 9#o, Magellan#o, Ulysses#o"),
        ("s_robot", "Name a famous robot or AI from fiction",
         "R2-D2#c, C-3PO#c, WALL-E#c, Terminator#c, HAL 9000=HAL#u, Data#u, Bender#u, Optimus Prime#u, Baymax#u, "
         "Ultron#u, Skynet#u, RoboCop#u, Dalek#u, EVE#u, Robby the Robot#r, K-9#r, Marvin#r, Johnny 5#r, GLaDOS#r, "
         "Cyberman#r, KITT#r, Ava#d, Bishop#d, Ash#d, Kryten#d, Gort#d, Mother#o, Holly#o, Twiki#o, Maria#o"),
        ("s_star", "Name a star or constellation",
         "The Sun=Sun#c, Orion#c, The Plough=Plough=Big Dipper#c, Leo#c, Sirius#u, Polaris=North Star#u, Betelgeuse#u, "
         "Ursa Major=Great Bear#u, Cassiopeia#u, Alpha Centauri#u, Andromeda#u, Pegasus#u, Scorpius=Scorpio#u, Taurus#u, "
         "Pleiades#u, Vega#r, Rigel#r, Aldebaran#r, Proxima Centauri#r, Antares#r, Cygnus#r, Draco#r, Lyra#r, Hercules#r, "
         "Arcturus#d, Canopus#d, Spica#d, Deneb#d, Altair#d, Capella#d, Fomalhaut#o, Carina#o, Eridanus#o"),
        ("s_astronaut", "Name a famous astronaut or cosmonaut",
         "Neil Armstrong#c, Buzz Aldrin#c, Yuri Gagarin#c, Tim Peake#u, Chris Hadfield#u, John Glenn#u, "
         "Helen Sharman#r, Valentina Tereshkova#r, Sally Ride#r, Alan Shepard#r, Michael Collins#r, Jim Lovell#r, "
         "Gene Cernan#d, Mae Jemison#d, Peggy Whitson#d, Scott Kelly#d, Alexei Leonov#d, Christa McAuliffe#d, "
         "Eileen Collins#d, Samantha Cristoforetti#d, Yang Liwei#o, Svetlana Savitskaya#o, Michael Foale#o, "
         "Thomas Pesquet#o, Pete Conrad#o"),
        ("s_onboard", "Name something you'd find on a spaceship",
         "Cockpit#c, Engine#c, Spacesuit#c, Fuel#c, Computer#c, Airlock#u, Oxygen tank#u, Escape pod#u, Control panel#u, "
         "Bridge#u, Hatch#u, Thruster#u, Robot#u, Solar panel#u, Radio#u, Window=Viewport#u, Antenna#u, Laser#r, Shield#r, "
         "Galley#r, Docking port#r, Cryo pod=Cryosleep pod#r, Teleporter#r, Reactor#r, Sleeping bag#d, Treadmill#d, "
         "Hydroponics#d, Gyroscope#d, Heat shield#d, Medbay#d"),
        ("s_show", "Name a sci-fi film or TV show",
         "Star Wars#c, Star Trek#c, Doctor Who#c, Alien#c, The Matrix#c, Blade Runner#u, Dune#u, Interstellar#u, "
         "Avatar#u, Gravity#u, The Martian#u, E.T.#u, Terminator#u, Black Mirror#u, Red Dwarf#r, Firefly#r, The Expanse#r, "
         "Battlestar Galactica#r, Arrival#r, The Thing#r, Contact#r, Stargate#r, Andor#r, Gattaca#d, Solaris#d, Moon#d, "
         "Ex Machina#d, Event Horizon#d, Babylon 5#d, Forbidden Planet#d, Metropolis#d, Farscape#o, Blake's 7#o, "
         "Silent Running#o"),
        ("s_element", "Name a chemical element",
         "Oxygen#c, Hydrogen#c, Carbon#c, Gold#c, Iron#c, Helium#c, Nitrogen#u, Silver#u, Copper#u, Lead#u, Sodium#u, "
         "Uranium#u, Neon#u, Calcium#u, Plutonium#r, Titanium#r, Zinc#r, Mercury#r, Tin#r, Chlorine#r, Argon#r, Lithium#r, "
         "Xenon#d, Krypton#d, Tungsten#d, Cobalt#d, Gallium#d, Selenium#d, Bismuth#o, Hafnium#o, Ytterbium#o, "
         "Promethium#o, Osmium#o"),
        ("s_unit", "Name a unit of measurement",
         "Metre=Meter#c, Second#c, Kilogram#c, Mile#c, Litre=Liter#u, Light-year=Light year#u, Volt#u, Watt#u, Kelvin#u, "
         "Byte#u, Joule#r, Newton#r, Ampere=Amp#r, Parsec#r, Hertz#r, Decibel#r, Calorie#r, Pascal#d, Tesla#d, Ohm#d, "
         "Coulomb#d, Mole#d, Fathom#d, Furlong#d, Astronomical unit#d, Candela#o, Lumen#o, Becquerel#o"),
        ("s_gadget", "Name a sci-fi gadget or technology",
         "Lightsaber#c, Ray gun=Laser gun#c, Phaser#u, Teleporter#u, Warp drive#u, Hoverboard#u, Jetpack#u, "
         "Time machine#u, Hyperdrive#u, Force field#u, Tricorder#r, Sonic screwdriver#r, Cloaking device#r, Replicator#r, "
         "Holodeck#r, Tractor beam#r, Neuralyzer#d, Flux capacitor#d, Babel fish#d, Stasis pod#d, Proton pack#d, "
         "Infinity Gauntlet#d, Holocron#o, Psychic paper#o, Dyson sphere#o, Positronic brain#o"),
    ],
    "victorian": [
        ("v_invention", "Name an invention from the Victorian era",
         "Telephone#c, Light bulb#c, Bicycle#u, Postage stamp#u, Steam engine#u, Typewriter#u, Telegraph#u, Camera#u, "
         "Phonograph#u, Toilet#u, Motor car#u, Radio#u, Electric light#u, Sewing machine#r, Christmas card#r, "
         "Penny Black#r, Electric motor#r, Refrigerator#r, Underground railway#r, Lawnmower#d, Pneumatic tyre#d, "
         "Fountain pen#d, Kaleidoscope#d, Bowler hat#d, Escalator#d, Rubber band#o, Jelly babies#o, Dishwasher#o, "
         "Jigsaw puzzle#o"),
        ("v_writer", "Name a Victorian novelist or poet",
         "Charles Dickens=Dickens#c, Charlotte Bronte#u, Emily Bronte#u, Thomas Hardy#u, George Eliot#u, Oscar Wilde#u, "
         "Lewis Carroll#u, Arthur Conan Doyle#u, Robert Louis Stevenson#u, Bram Stoker#u, H.G. Wells=HG Wells#u, "
         "Tennyson=Alfred Tennyson#r, Elizabeth Gaskell#r, Anne Bronte#r, Wilkie Collins#r, Anthony Trollope#r, "
         "Rudyard Kipling#r, Elizabeth Barrett Browning#d, Robert Browning#d, Christina Rossetti#d, William Thackeray#d, "
         "Thomas Carlyle#d, Edward Lear#d, George Meredith#o, Gerard Manley Hopkins#o, Matthew Arnold#o, "
         "Algernon Swinburne#o, Mary Elizabeth Braddon#o"),
        ("v_person", "Name a famous Victorian (a real person)",
         "Queen Victoria#c, Prince Albert#c, Charles Darwin#c, Florence Nightingale#c, Isambard Kingdom Brunel=Brunel#u, "
         "Ada Lovelace#u, Benjamin Disraeli#u, William Gladstone#u, Jack the Ripper#u, Mary Seacole#r, "
         "Emmeline Pankhurst#r, David Livingstone#r, Charles Babbage#r, Michael Faraday#r, Robert Peel#r, "
         "Lord Palmerston#d, Joseph Lister#d, Elizabeth Garrett Anderson#d, Grace Darling#d, John Snow#d, "
         "Isabella Beeton=Mrs Beeton#d, General Gordon#d, Thomas Barnardo=Dr Barnardo#d, Octavia Hill#o, "
         "Joseph Bazalgette#o, Annie Besant#o"),
        ("v_clothing", "Name an item of Victorian clothing",
         "Top hat#c, Corset#c, Bonnet#c, Gloves#c, Crinoline#u, Bustle#u, Waistcoat#u, Cravat#u, Frock coat#u, Shawl#u, "
         "Bowler hat#u, Petticoat#u, Cape#u, Pocket watch#u, Parasol#u, Stockings#u, Monocle#r, Spats#r, Tailcoat#r, "
         "Pinafore#r, Smoking jacket#r, Bloomers#r, Deerstalker#r, Chemise#d, Muff#d, Boater#d, Fob#d, "
         "Mutton chop sleeves#o, Ulster coat#o, Chatelaine#o"),
        ("v_transport", "Name a mode of transport",
         "Steam train=Train#c, Horse and carriage=Carriage#c, Bicycle#c, Penny-farthing#u, Hansom cab#u, Omnibus#u, "
         "Tram#u, Steamship#u, Hot air balloon#u, Narrowboat=Canal boat#u, Stagecoach#u, Underground=Tube#u, "
         "Rickshaw#r, Velocipede#r, Paddle steamer#r, Tricycle#r, Sedan chair#d, Airship#d, Clipper#d, Gig#d, "
         "Funicular#d, Brougham#o, Landau#o, Phaeton#o, Dog cart#o"),
        ("v_pastime", "Name a Victorian parlour game or pastime",
         "Charades#c, Cards#c, Croquet#u, Chess#u, Blind man's buff#u, Hide and seek#u, Draughts#u, Musical chairs#u, "
         "Piano#u, Tennis#u, Cricket#u, Sardines#r, Backgammon#r, Snap#r, Whist#r, Embroidery#r, Seances#r, Dominoes#r, "
         "Reading aloud#r, Billiards#r, Hunt the thimble#d, Consequences#d, Bagatelle#d, Archery#d, Postman's knock#d, "
         "Magic lantern#d, Snapdragon#o, Forfeits#o, Spillikins#o, Tableaux vivants#o"),
        ("v_room", "Name a room in a grand house",
         "Kitchen#c, Library#c, Dining room#c, Bedroom#c, Parlour#u, Drawing room#u, Ballroom#u, Study#u, Nursery#u, "
         "Conservatory#u, Pantry#u, Wine cellar=Cellar#u, Attic#u, Scullery#r, Larder#r, Billiard room#r, Morning room#r, "
         "Servants' hall#r, Gallery#r, Laundry#r, Chapel#r, Butler's pantry#d, Smoking room#d, Boudoir#d, Gun room#d, "
         "Orangery#d, Still room#o, Muniment room#o, Housekeeper's room#o"),
        ("v_job", "Name a Victorian occupation",
         "Chimney sweep#c, Maid#c, Butler#c, Doctor#c, Governess#u, Blacksmith#u, Coachman#u, Footman#u, Lamplighter#u, "
         "Cook#u, Factory worker#u, Miner#u, Nanny#u, Policeman=Bobby#u, Cobbler#u, Mudlark#r, Costermonger#r, "
         "Matchgirl#r, Rat catcher#r, Scullery maid#r, Milliner#r, Gamekeeper#r, Tosher#d, Crossing sweeper#d, "
         "Wet nurse#d, Telegraph boy#d, Ostler#d, Navvy#d, Pure finder#o, Knocker-upper#o"),
        ("v_london", "Name a Victorian building or landmark in London",
         "Big Ben#c, Houses of Parliament#c, Tower Bridge#c, Crystal Palace#u, Royal Albert Hall#u, "
         "Natural History Museum#u, St Pancras#u, Victoria and Albert Museum=V&A#u, Clock Tower#u, Nelson's Column#u, "
         "Albert Memorial#r, Paddington Station#r, Science Museum#r, Marble Arch#r, Highgate Cemetery#r, "
         "Kew Palm House=Palm House#d, Leadenhall Market#d, Smithfield Market#d, Royal Courts of Justice#d, "
         "Albert Bridge#d, Battersea Park#d, Holloway Prison#o, Abbey Mills Pumping Station#o, Crossness Pumping Station#o"),
        ("v_tea", "Name a tea or tea-time treat",
         "Earl Grey#c, Scone#c, English breakfast#c, Cucumber sandwich#u, Darjeeling#u, Assam#u, Victoria sponge#u, "
         "Crumpet#u, Shortbread#u, Teacake#u, Eclair#u, Lemon drizzle#u, Clotted cream#u, Jam tart#u, Green tea#u, "
         "Muffin#u, Lapsang souchong#r, Battenberg#r, Macaron#r, Ceylon#r, Oolong#r, Bakewell tart#r, Madeira cake#d, "
         "Eccles cake#d, Chelsea bun#d, Fondant fancy#d, Seed cake#o, Parkin#o, Gunpowder tea#o"),
        ("v_gothic", "Name a gothic or ghost-story creature or villain",
         "Ghost#c, Vampire#c, Dracula#c, Werewolf#u, Banshee#u, Headless horseman#u, Phantom#u, "
         "Frankenstein's monster=Frankenstein#u, Mr Hyde#u, Poltergeist#u, Mummy#u, Wraith#r, Spectre#r, Ghoul#r, "
         "Doppelganger#r, Invisible Man#r, Sweeney Todd#r, Black dog#d, Will-o'-the-wisp#d, Grey lady#d, "
         "Lady in white#d, Dorian Gray#d, Spring-heeled Jack#o, Barghest#o, Carmilla#o"),
        ("v_lab", "Name something in a Victorian scientist's laboratory",
         "Microscope#c, Test tube#c, Bunsen burner#c, Beaker#u, Flask#u, Telescope#u, Magnifying glass#u, Scales#u, "
         "Thermometer#u, Specimen jar#u, Skeleton#u, Fossil#u, Globe#u, Magnet#u, Notebook#u, Barometer#r, Pipette#r, "
         "Battery=Voltaic pile#r, Prism#r, Mortar and pestle#r, Tesla coil#r, Retort#d, Crucible#d, Alembic#d, "
         "Leyden jar#o, Galvanometer#o, Spectroscope#o"),
    ],
    "fantasy": [
        ("f_creature", "Name a mythical creature",
         "Dragon#c, Unicorn#c, Mermaid#c, Troll#c, Goblin#c, Phoenix#u, Griffin=Gryphon#u, Centaur#u, Minotaur#u, "
         "Pegasus#u, Sphinx#u, Cyclops#u, Yeti#u, Hydra#r, Basilisk#r, Kraken#r, Chimera#r, Wyvern#r, Banshee#r, "
         "Leviathan#r, Hippogriff#r, Gorgon#r, Manticore#d, Cockatrice#d, Kelpie#d, Selkie#d, Roc#d, Thunderbird#d, "
         "Kitsune#d, Qilin#o, Bunyip#o, Amphisbaena#o, Simurgh#o"),
        ("f_wizard", "Name a famous wizard or witch from fiction or legend",
         "Gandalf#c, Merlin#c, Harry Potter#c, Dumbledore#c, Hermione=Hermione Granger#u, Voldemort#u, "
         "Wicked Witch of the West#u, Doctor Strange#u, White Witch=Jadis#u, Saruman#r, Morgan le Fay#r, Rincewind#r, "
         "Glinda#r, Sabrina#r, Baba Yaga#r, Yennefer#r, Granny Weatherwax#d, Raistlin#d, Prospero#d, Circe#d, Howl#d, "
         "Radagast#d, Willow Rosenberg#d, Elminster#o, Ged=Sparrowhawk#o, Tim the Enchanter#o"),
        ("f_weapon", "Name a weapon in a fantasy armoury",
         "Sword#c, Bow#c, Axe#c, Spear#u, Dagger#u, Mace#u, Crossbow#u, Warhammer#u, Longbow#u, Staff#u, Katana#u, "
         "Shield#u, Halberd#r, Flail#r, Lance#r, Trident#r, Scimitar#r, Claymore#r, Rapier#r, Sling#r, Javelin#r, "
         "Morning star#d, Glaive#d, Quarterstaff#d, Falchion#d, War scythe#o, Bardiche#o, Zweihander#o"),
        ("f_book", "Name a fantasy book or series",
         "The Lord of the Rings#c, The Hobbit#c, Harry Potter#c, A Song of Ice and Fire=Game of Thrones#c, "
         "The Chronicles of Narnia=Narnia#c, Discworld#u, The Wheel of Time#u, His Dark Materials#u, The Witcher#u, "
         "Eragon#u, The Princess Bride#u, Alice in Wonderland#u, Percy Jackson#u, Earthsea#r, Mistborn#r, "
         "The Name of the Wind#r, Redwall#r, Stardust#r, Howl's Moving Castle#r, Wicked#r, The Neverending Story#r, "
         "The Last Unicorn#d, Gormenghast#d, The Once and Future King#d, Dragonlance#d, The Dark Is Rising#d, "
         "Abhorsen#o, The Belgariad#o"),
        ("f_potion", "Name a potion ingredient",
         "Herbs#c, Mushroom#c, Feather#c, Frog#c, Eye of newt#u, Toad#u, Mandrake#u, Dragon's blood#u, Bat wing#u, "
         "Garlic#u, Honey#u, Salt#u, Spider#u, Snake venom#u, Moss#u, Lavender#u, Rosemary#u, Unicorn hair#r, "
         "Phoenix feather#r, Nightshade#r, Wolfsbane#r, Silver#r, Sage#r, Belladonna#r, Thyme#r, Moonwater#d, Bezoar#d, "
         "Asphodel#d, Mugwort#d, Sulphur#d, Myrrh#d, Hellebore#o, Quicksilver#o"),
        ("f_race", "Name a fantasy race or people",
         "Elf#c, Dwarf#c, Orc#c, Hobbit#c, Goblin#c, Troll#u, Giant#u, Gnome#u, Halfling#u, Fairy#u, Ogre#u, Pixie#u, "
         "Leprechaun#u, Ent#r, Centaur#r, Merfolk#r, Dryad#r, Tiefling#r, Dragonborn#r, Nymph#r, Satyr#r, Sprite#r, "
         "Valkyrie#r, Kobold#d, Gnoll#d, Drow#d, Changeling#d, Lizardfolk#d, Goliath#o, Brownie#o"),
        ("f_place", "Name a place in a fantasy kingdom",
         "Castle#c, Tavern#c, Dungeon#c, Forest#c, Tower#u, Throne room#u, Village#u, Market#u, Blacksmith#u, Temple#u, "
         "Cave#u, Moat#u, Bridge#u, Library#u, Graveyard#r, Ruins#r, Keep#r, Citadel#r, Mine#r, Harbour#r, Swamp#r, "
         "Crypt#r, Mage's tower#r, Monastery#d, Barracks#d, Alchemist's shop#d, Shrine#d, Mead hall#d, Portcullis#d, "
         "Catacombs#d, Scriptorium#o, Oubliette#o"),
        ("f_dragon", "Name a famous dragon from fiction or myth",
         "Smaug#c, Toothless#c, Puff the Magic Dragon=Puff#u, Drogon#u, Saphira#u, Spyro#u, Charizard#u, Maleficent#u, "
         "Falkor#r, Norbert#r, Fafnir#r, Mushu#r, Elliott#r, Haku#r, Hungarian Horntail#r, Shenron#r, Dragonite#r, "
         "Glaurung#d, Ladon#d, Viserion#d, Rhaegal#d, Tiamat#d, Jormungandr#d, Y Ddraig Goch=Welsh dragon#d, "
         "Quetzalcoatl#d, Draco#d, Ancalagon#o, Nidhogg#o, Bahamut#o, Errol#o"),
        ("f_object", "Name a magical object",
         "Wand#c, Crystal ball#c, Magic carpet#u, Invisibility cloak#u, Philosopher's stone#u, Excalibur#u, "
         "The One Ring=One Ring#u, Spellbook#u, Amulet#u, Holy Grail#u, Magic lamp#u, Broomstick#u, Magic mirror#u, "
         "Palantir#r, Glass slipper#r, Seven-league boots#r, Elixir#r, Horcrux#r, Sorting Hat#r, Time-turner#r, "
         "Rune stone#r, Mjolnir#r, Pandora's box#r, Golden fleece#r, Bag of holding#d, Arkenstone#d, Aegis#d, "
         "Silmaril#o, Gjallarhorn#o, Hand of Glory#o, Draupnir#o"),
        ("f_spell", "Name a type of spell or magic",
         "Fireball#c, Healing#c, Invisibility#u, Teleportation#u, Curse#u, Enchantment#u, Illusion#u, Levitation#u, "
         "Transformation#u, Lightning#u, Charm#u, Summoning#u, Shield#u, Necromancy#r, Divination#r, Shapeshifting#r, "
         "Telekinesis#r, Hex#r, Transmutation#r, Resurrection#r, Mind control#r, Polymorph#d, Scrying#d, Glamour#d, "
         "Ward#d, Counterspell#d, Petrification#d, Abjuration#o, Geas#o"),
        ("f_god", "Name a Greek or Norse god",
         "Zeus#c, Thor#c, Odin#c, Loki#c, Poseidon#c, Hades#u, Athena#u, Apollo#u, Aphrodite#u, Ares#u, Hermes#u, "
         "Freya#u, Hera#u, Artemis#u, Dionysus#r, Hephaestus#r, Demeter#r, Frigg#r, Tyr#r, Heimdall#r, Persephone#r, "
         "Eros#r, Nike#r, Pan#r, Baldur#d, Hestia#d, Njord#d, Hel#d, Freyr#d, Hecate#d, Bragi#o, Idun#o, Vidar#o, Ullr#o"),
        ("f_hero", "Name a legendary knight or hero",
         "King Arthur#c, Lancelot#c, Robin Hood#c, Hercules=Heracles#c, Achilles#u, Perseus#u, Beowulf#u, Gawain#u, "
         "Galahad#u, Theseus#u, Jason#u, Odysseus#u, Saint George#u, Joan of Arc#u, Aragorn#u, Percival#r, Tristan#r, "
         "Siegfried#r, El Cid#r, Mordred#r, Gilgamesh#r, Brienne of Tarth#r, Link#r, Conan#r, William Wallace#r, "
         "Hector#r, Bedivere#d, Gareth#d, Cu Chulainn#d, Roland#d, Sir Kay#d"),
    ],
    "caveman": [
        ("c_iceage", "Name an Ice Age animal",
         "Mammoth=Woolly mammoth#c, Sabre-toothed tiger=Sabre tooth tiger=Smilodon#c, Woolly rhinoceros=Woolly rhino#u, "
         "Cave bear#u, Reindeer#u, Bison#u, Wild horse#u, Wolf#u, Elk#u, Giant ground sloth=Ground sloth#r, Dire wolf#r, "
         "Mastodon#r, Cave lion#r, Arctic fox#r, Musk ox#r, Megaloceros=Irish elk#d, Glyptodon#d, Aurochs#d, "
         "Cave hyena=Hyena#d, Lemming#d, Saiga#o, Toxodon#o, Doedicurus#o"),
        ("c_stone", "Name something made of stone",
         "Wall#c, Statue#c, Pebble#c, Axe#u, Arrowhead#u, Castle#u, Bridge#u, Spear tip#u, Pyramid#u, Grave#u, "
         "Stonehenge#u, Path#u, Sculpture#u, Knife#u, Gravestone=Tombstone#u, Fireplace#r, Mill#r, Table#r, Bench#r, "
         "Well#r, Hammer#r, Flint knife#r, Grindstone#r, Sphinx#r, Mortar#d, Cairn#d, Menhir#d, Obelisk#d, Lighthouse#d, "
         "Dolmen#o, Quern#o"),
        ("c_rock", "Name a type of rock",
         "Granite#c, Marble#c, Limestone#c, Sandstone#u, Slate#u, Chalk#u, Flint#u, Basalt#u, Obsidian#u, Clay#u, "
         "Pumice#r, Shale#r, Quartz#r, Coal#r, Gneiss#d, Schist#d, Dolomite#d, Andesite#d, Conglomerate#d, Jet#d, "
         "Soapstone#d, Mudstone#d, Gabbro#o, Tuff#o, Breccia#o, Diorite#o"),
        ("c_cave", "Name something you'd find in a cave",
         "Bat#c, Stalactite#c, Stalagmite#c, Water#c, Rocks#c, Spider#u, Bear#u, Crystal#u, Moss#u, Darkness#u, "
         "Cave painting#u, Bones#u, Echo#u, Fire#u, Underground lake#r, Mushroom#r, Treasure#r, Fossil#r, Troll#r, "
         "Dragon#r, Blind fish#d, Glow-worm#d, Guano#d, Salamander#d, Crayfish#d, Olm#o, Flowstone#o, Helictite#o, "
         "Moon milk#o, Cave pearl#o"),
        ("c_tool", "Name a tool early humans used",
         "Spear#c, Hand axe=Axe#c, Club#c, Knife#u, Bow and arrow#u, Hammerstone#u, Fire#u, Rope#u, Torch#u, Pottery#u, "
         "Needle#r, Scraper#r, Sling#r, Harpoon#r, Fishing net#r, Grinding stone#r, Basket#r, Hide#r, Bone needle#r, "
         "Boomerang#r, Atlatl=Spear thrower#d, Awl#d, Bolas#d, Adze#d, Chopper#d, Digging stick#d, Burin#o"),
        ("c_food", "Name a food a caveman might eat",
         "Meat#c, Berries#c, Fish#c, Nuts#c, Mammoth#u, Roots#u, Mushrooms#u, Eggs#u, Honey#u, Fruit#u, Seeds#u, "
         "Deer=Venison#u, Rabbit#u, Bone marrow#r, Insects#r, Grubs#r, Shellfish#r, Bison#r, Leaves#r, Acorns#d, "
         "Snails#d, Seaweed#d, Tubers#d, Wild grain#d, Horse#d, Mussels#d, Hazelnuts#d, Crayfish#o, Cattail#o, Blood#o"),
        ("c_site", "Name a famous prehistoric site or find",
         "Stonehenge#c, Lascaux#u, Chauvet#r, Altamira#r, Otzi=Otzi the Iceman=Iceman#r, Avebury#r, Lucy#r, "
         "Gobekli Tepe#d, Skara Brae#d, Cheddar Man#d, Newgrange#d, Cheddar Gorge#d, Olduvai Gorge#d, "
         "Venus of Willendorf#d, Silbury Hill#d, Carnac#d, La Brea Tar Pits#d, Kents Cavern#o, Happisburgh#o, "
         "Boxgrove#o, Star Carr#o, Creswell Crags#o, Swanscombe#o, Laetoli#o"),
        ("c_sky", "Name something you'd see in the sky",
         "Sun#c, Moon#c, Clouds#c, Stars#c, Birds#c, Rainbow#u, Lightning#u, Aeroplane=Plane#u, Comet#u, Rain#u, Snow#u, "
         "Eagle#u, Meteor#u, Shooting star#r, Northern lights=Aurora#r, Eclipse#r, Planet#r, Smoke#r, Kite#r, Bat#r, "
         "Mist#r, Milky Way#d, Hailstones#d, Halo#d, Satellite#d, Sun dog#o, Noctilucent cloud#o, Mammatus cloud#o"),
        ("c_dino", "Name a prehistoric creature",
         "Tyrannosaurus rex=T-rex=T rex#c, Triceratops#c, Velociraptor=Raptor#c, Stegosaurus#c, Brachiosaurus#u, "
         "Diplodocus#u, Pterodactyl#u, Ankylosaurus#u, Spinosaurus#u, Megalodon#u, Iguanodon#r, Allosaurus#r, "
         "Parasaurolophus#r, Mosasaurus#r, Plesiosaur#r, Archaeopteryx#r, Pachycephalosaurus#d, Dimetrodon#d, "
         "Trilobite#d, Ammonite#d, Compsognathus#d, Carnotaurus#d, Dilophosaurus#d, Gallimimus#d, Ichthyosaur#d, "
         "Quetzalcoatlus#d, Megalosaurus#d, Therizinosaurus#o, Baryonyx#o, Hallucigenia#o"),
        ("c_sound", "Name a sound a caveman might make",
         "Ugh#c, Grunt#c, Ooga#u, Roar#u, Growl#u, Shout#u, Yell#u, Laugh#u, Drum#u, Clap#u, Burp=Belch#u, Grr#u, "
         "Hum#r, Bang#r, Howl#r, Whistle#r, Hiss#r, Snore#r, Chant#r, Click#d, Sigh#d, Humph#d, Bellow#d, Yodel#o, Ululate#o"),
        ("c_land", "Name a natural landform",
         "Mountain#c, River#c, Hill#c, Valley#c, Lake#c, Cliff#u, Cave#u, Volcano#u, Canyon#u, Desert#u, Waterfall#u, "
         "Glacier#u, Island#u, Beach#u, Plateau#r, Fjord#r, Gorge#r, Delta#r, Peninsula#r, Dune#r, Sinkhole#r, Mesa#d, "
         "Butte#d, Moraine#d, Tor#d, Atoll#d, Oxbow lake#d, Spit#d, Drumlin#o, Esker#o, Arete#o, Cirque=Corrie#o"),
        ("c_fur", "Name an animal with fur",
         "Bear#c, Dog#c, Cat#c, Rabbit#c, Wolf#u, Fox#u, Squirrel#u, Mouse#u, Lion#u, Tiger#u, Beaver#u, Polar bear#u, "
         "Llama#u, Otter#r, Badger#r, Mink#r, Chinchilla#r, Lynx#r, Yak#r, Snow leopard#r, Alpaca#r, Stoat=Ermine#d, "
         "Wolverine#d, Marten#d, Sable#d, Musk ox#d, Arctic hare#d, Pika#o, Hyrax#o, Kinkajou#o"),
    ],
    "romcom": [
        ("r_film", "Name a romantic film",
         "Titanic#c, The Notebook#c, Notting Hill#c, Love Actually#c, Pretty Woman#u, When Harry Met Sally#u, "
         "Four Weddings and a Funeral#u, Bridget Jones's Diary=Bridget Jones#u, Dirty Dancing#u, La La Land#u, "
         "Pride and Prejudice#u, Mamma Mia#u, Grease#u, Sleepless in Seattle#r, You've Got Mail#r, Crazy Rich Asians#r, "
         "10 Things I Hate About You#r, Casablanca#r, Roman Holiday#r, About Time#r, The Holiday#r, Amelie#r, "
         "Groundhog Day#r, Clueless#r, Ghost#r, Before Sunrise#d, Annie Hall#d, Moonstruck#d, Brief Encounter#d, "
         "Shakespeare in Love#d, Splash#d, Harold and Maude#o, It Happened One Night#o, The Philadelphia Story#o, "
         "Muriel's Wedding#o"),
        ("r_gift", "Name a romantic gift",
         "Flowers#c, Chocolates#c, Roses#c, Jewellery=Jewelry#c, Ring#u, Necklace#u, Perfume#u, Teddy bear#u, "
         "Love letter#u, Card#u, Champagne#u, Bracelet#u, Candles#u, Earrings#u, Poem#r, Mixtape=Playlist#r, Locket#r, "
         "Scrapbook#r, Photo album#r, Watch#r, Spa day#r, Holiday#r, Handmade gift#r, Breakfast in bed#r, "
         "Star named after them=Star#d, Love lock#d, Serenade#d, Origami#d, Sweater#d, Puppy#d, Cufflinks#o, "
         "Pressed flower#o"),
        ("r_couple", "Name a famous fictional couple",
         "Romeo and Juliet#c, Elizabeth and Darcy=Darcy and Elizabeth#c, Jack and Rose#c, Ross and Rachel#c, "
         "Noah and Allie#u, Harry and Sally#u, Jim and Pam#u, Belle and the Beast=Beauty and the Beast#u, "
         "Cinderella and Prince Charming#u, Shrek and Fiona#u, Lady and the Tramp#u, Mickey and Minnie#u, "
         "Han and Leia#u, Kermit and Miss Piggy#u, Danny and Sandy#u, Homer and Marge#u, Ron and Hermione#u, "
         "Westley and Buttercup#r, Tristan and Isolde#r, Heathcliff and Cathy#r, Antony and Cleopatra#r, "
         "Jane and Rochester#r, Carl and Ellie#r, Gomez and Morticia#r, Johnny and Baby#r, Gatsby and Daisy#r, "
         "Mulder and Scully#d, Buffy and Angel#d, Leslie and Ben#d, Orpheus and Eurydice#d, Lancelot and Guinevere#d, "
         "Pyramus and Thisbe#o, Abelard and Heloise#o"),
        ("r_date", "Name a classic first-date activity",
         "Dinner#c, Cinema=Movies#c, Coffee#c, Drinks#c, Walk#u, Picnic#u, Bowling#u, Mini golf#u, Museum#u, "
         "Ice skating#u, Concert#u, Theatre#r, Karaoke#r, Cooking class#r, Zoo#r, Aquarium#r, Escape room#r, Pub quiz#r, "
         "Board games#r, Stargazing#r, Arcade#r, Hiking#r, Wine tasting#d, Pottery class#d, Punting#d, Rock climbing#d, "
         "Comedy show#d, Axe throwing#d, Salsa class#d, Go-karting#d, Hot air balloon#o, Life drawing#o"),
        ("r_song", "Name a famous love song",
         "My Heart Will Go On#c, I Will Always Love You#c, Can't Help Falling in Love#u, Perfect#u, All of Me#u, "
         "Your Song#u, Unchained Melody#u, Thinking Out Loud#u, Crazy in Love#u, Total Eclipse of the Heart#u, "
         "Can You Feel the Love Tonight#u, Love Me Tender#r, Wonderful Tonight#r, At Last#r, Endless Love#r, Something#r, "
         "Make You Feel My Love#r, I Want to Hold Your Hand#r, The Way You Look Tonight#r, Islands in the Stream#d, "
         "Kiss Me#d, God Only Knows#d, In My Life#d, Layla#d, Ho Hey#d, Lovefool#d, Wild Horses#o, Harvest Moon#o, Maps#o"),
        ("r_petname", "Name a pet name for a partner",
         "Darling#c, Honey#c, Babe#c, Sweetheart#c, Love#c, Baby#u, Sweetie#u, Dear#u, Sugar#u, Cutie#u, Hun#u, "
         "Gorgeous#u, Bae#u, Pumpkin#r, Angel#r, Pet#r, Princess#r, Handsome#r, Boo#r, Sunshine#r, Muffin#d, Cupcake#d, "
         "Snookums#d, Duck#d, Poppet#d, Treacle#d, Lovebug#d, Petal#d, Schnookums#o, Chuck#o, Sausage#o"),
        ("r_city", "Name a romantic city",
         "Paris#c, Venice#c, Rome#c, Florence#u, Barcelona#u, Vienna#u, Prague#u, Santorini#u, Amsterdam#u, New York#u, "
         "Kyoto#r, Lisbon#r, Bruges#r, Budapest#r, Seville#r, Edinburgh#r, Verona#r, Copenhagen#d, Dubrovnik#d, "
         "Marrakech#d, Cape Town#d, Quebec City#d, Salzburg#d, Positano#d, Bath#d, Udaipur#o, Hallstatt#o, Ljubljana#o, "
         "Charleston#o"),
        ("r_flower", "Name a flower",
         "Rose#c, Tulip#c, Daisy#c, Sunflower#c, Lily#c, Orchid#u, Daffodil#u, Lavender#u, Carnation#u, Poppy#u, "
         "Peony#u, Bluebell#u, Violet#u, Marigold#u, Snowdrop#u, Hydrangea#r, Iris#r, Chrysanthemum#r, Lotus#r, "
         "Jasmine#r, Gardenia#r, Magnolia#r, Dahlia#r, Forget-me-not#r, Camellia#d, Freesia#d, Edelweiss#d, Foxglove#d, "
         "Ranunculus#d, Anemone#d, Snapdragon#d, Hellebore#o, Protea#o"),
        ("r_wedding", "Name a wedding tradition",
         "Bouquet toss=Throwing the bouquet#c, First dance#c, Wedding cake#c, Rings#c, Vows#c, Something blue#u, Veil#u, "
         "Speeches=Best man speech#u, Confetti#u, Hen do=Hen party#u, Stag do#u, Walking down the aisle#u, "
         "Cutting the cake#u, Bridesmaids#u, Kiss the bride#u, Garter toss#r, Carrying over the threshold#r, "
         "Something borrowed#r, Rice throwing#r, Not seeing the bride before the wedding#r, Tin cans on the car#d, "
         "Jumping the broom#d, Handfasting#d, Breaking the glass#d, Ceilidh#d, Sugared almonds#d, "
         "Sixpence in the shoe#o, Unity candle#o"),
        ("r_rhyme", "Name a word that rhymes with 'love'",
         "Dove#c, Above#c, Glove#c, Shove#u, Of#u, Turtledove#r, Thereof#d, Foxglove#o, Hereof#o, Whereof#o, Ladylove#o"),
        ("r_author", "Name a famous romance author or love poet",
         "Jane Austen#c, William Shakespeare=Shakespeare#c, Nicholas Sparks#u, Lord Byron=Byron#u, Danielle Steel#u, "
         "Emily Bronte#u, Charlotte Bronte#u, Colleen Hoover#u, Barbara Cartland#r, Elizabeth Barrett Browning#r, "
         "Jilly Cooper#r, Nora Roberts#r, John Keats=Keats#r, Pablo Neruda#r, Rumi#r, Sally Rooney#r, Jojo Moyes#r, "
         "Sophie Kinsella#r, Julia Quinn#r, Robert Burns#r, Georgette Heyer#d, Marian Keyes#d, Sappho#d, "
         "Percy Shelley#d, Diana Gabaldon#d, Christina Rossetti#d, Ovid#o, Petrarch#o, Catullus#o"),
        ("r_valentine", "Name something associated with Valentine's Day",
         "Roses#c, Hearts#c, Chocolate#c, Cupid#c, Cards#c, Kiss#u, Red#u, Pink#u, Teddy bear#u, Love letter#u, "
         "Dinner date#u, Candles#u, Balloons#u, February 14th=14th February#u, Champagne#r, Arrow#r, Doves#r, Lace#r, "
         "Lovebirds#r, Secret admirer#r, Poem#r, Saint Valentine#r, Bow and arrow#r, Conversation hearts#d, "
         "Lupercalia#o, Love spoons#o"),
    ],
}
