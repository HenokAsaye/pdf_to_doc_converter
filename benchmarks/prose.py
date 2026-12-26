"""Text to fill the benchmark's documents with."""

from __future__ import annotations

import random

_SENTENCES = (
    "The ferry leaves the old harbour at seven and reaches the island before the shops open.",
    "Nobody had measured the depth of the lake until a school class did it with a rope.",
    "Bread rises more slowly in winter, so the bakers begin their work an hour earlier.",
    "Three of the bridges were rebuilt in stone after the flood of 1887.",
    "A good map leaves out almost everything and is useful because of it.",
    "The library lends tools as well as books, from ladders to sewing machines.",
    "Our survey reached 412 households, of which 68% answered every question.",
    "Snow closed the pass for eleven days, and the post was carried over on skis.",
    "Most of the orchard was planted by a retired sailor who disliked the sea.",
    "The clock in the square has been four minutes fast for as long as anyone remembers.",
    "Rainwater from the roof is stored in two tanks and used to water the seedlings.",
    "When the mill closed, its workers bought the looms and opened a cooperative.",
    "The committee asked for quotes from five suppliers and received only two.",
    "Swifts return in the first week of May and leave again before the end of August.",
    "Each lantern burns for about nine hours on half a litre of oil.",
    "The recipe calls for butter, but olive oil gives a lighter crust.",
    "Visitors are asked to close the gate, because the goats are clever and patient.",
    "Fewer than one in ten of the letters had ever been opened.",
    "The new timetable adds a late train on Fridays and removes the one at noon.",
    "Paint made from local clay lasts longer on these walls than anything bought in a tin.",
    "An engineer from the coast designed the pump, and a blacksmith made it work.",
    "The choir rehearses in the boathouse, where the echo hides small mistakes.",
    "Prices rose by 4.5% over the year, while wages stayed where they were.",
    "Wolves were last seen in the valley in 1931, although the stories continued.",
    "The museum keeps its largest canoe outdoors, under a roof built for the purpose.",
    "Children under twelve travel free if an adult holds a weekly ticket.",
    "It took two winters to translate the diary and a third to agree on the title.",
    "The soil near the river is dark and heavy, and carrots grown in it come out crooked.",
    "Volunteers repainted the lighthouse in six days, using 90 litres of white paint.",
    "A second well was dug behind the school when the first turned salty.",
    "The auction raised enough to repair the organ and to tune the piano.",
    "Every household received a printed notice, a map, and a small packet of seeds.",
    "Glass from the greenhouse was reused in the windows of the workshop.",
    "The judges could not decide between the plum jam and the pickled walnuts.",
    "Fog is common here until ten o'clock, so the airfield opens late.",
    "She kept the receipts in a biscuit tin, sorted by colour instead of date.",
    "The path follows the railway for a mile and then climbs through beech woods.",
    "Electric boats are quieter, but they must be charged twice on a long day.",
    "Half of the budget goes on heating, and most of that escapes through the roof.",
    "The oldest tree in the park was already tall when the town was founded.",
    "Beekeepers from both villages share one extractor and argue about whose turn it is.",
    "A film crew stayed for a month and left behind a perfectly good staircase.",
    "The survey found otters at nine of the fourteen sites, up from two a decade ago.",
    "Tickets can be returned until the day before the concert for a full refund.",
    "The harbour master writes the weather on a slate outside the office each morning.",
    "Two sisters run the print shop, one setting the type and the other the prices.",
)


class Prose:
    """Paragraphs of sentences in an order that seed decides. No sentence comes
    back until all have been used."""

    def __init__(self, seed: int) -> None:
        self._random = random.Random(seed)
        self._left: list[str] = []

    def paragraph(self, sentences: int = 4) -> str:
        return " ".join(self._next() for _ in range(sentences))

    def _next(self) -> str:
        if not self._left:
            self._left = list(_SENTENCES)
            self._random.shuffle(self._left)
        return self._left.pop()
