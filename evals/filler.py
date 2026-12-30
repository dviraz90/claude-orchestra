"""Ordinary PHP code around the code that matters, so that a run can't read a whole fixture in one go.

`"filler"` in fixture.json is a list of parts: the namespace, the folders, how the project calls its overviews, which areas, and
the fields of some, so that the files look like the real ones and turn up for the same search words. The same files come out
every time, and their tests pass.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

HEAD = "<?php\n\ndeclare(strict_types=1);\n\n"
# name -> (PHP type, two example values, how an overview prints it)
FIELDS = {
    "name": ("string", ("'North'", "'South'"), "{$item->name}"),
    "place": ("string", ("'Mill Lane 3'", "'Harbour Road 8'"), "{$item->place}"),
    "phone": ("string", ("'555-0101'", "'555-0102'"), "tel. {$item->phone}"),
    "company": ("string", ("'Tall Ships Ltd'", "'Red Barn Ltd'"), "{$item->company}"),
    "amount": ("int", ("3", "12"), "{$item->amount} pieces"),
    "priceCents": ("int", ("1250", "4000"), "{$item->priceCents} cents"),
    "startsOn": ("\\DateTimeImmutable", ("new \\DateTimeImmutable('2026-03-01')", "new \\DateTimeImmutable('2026-10-05')"),
                 "{$item->startsOn->format('d-m-Y')}"),
    "birthDate": ("\\DateTimeImmutable", ("new \\DateTimeImmutable('1990-03-01')", "new \\DateTimeImmutable('2001-10-05')"),
                  "born {$item->birthDate->format('d-m-Y')}"),
    "minimumAge": ("int", ("16", "18"), "from {$item->minimumAge} years"),
    "juniorTeam": ("string", ("'Judo juniors'", "'Climbing juniors'"), "for the {$item->juniorTeam}"),
    "label": ("string", ("'Red tag'", "'Blue tag'"), "label {$item->label}"),
    "street": ("string", ("'Mill Lane 3'", "'Harbour Road 8'"), "{$item->street}"),
    "town": ("string", ("'4022 Millbrook'", "'4021 Portside'"), "{$item->town}"),
    "product": ("string", ("'Blue mug'", "'Oak tray'"), "about {$item->product}"),
    "category": ("string", ("'Kitchen'", "'Garden'"), "{$item->category}"),
    "discontinuedOn": ("\\DateTimeImmutable", ("new \\DateTimeImmutable('2026-03-01')", "new \\DateTimeImmutable('2026-10-05')"),
                       "discontinued on {$item->discontinuedOn->format('d-m-Y')}"),
}
# One folder each, with the fields after `name`.
AREAS = {
    "Locker": ("place", "priceCents"), "Key": ("place", "phone"), "Volunteer": ("phone", "startsOn"),
    "Sponsor": ("company", "priceCents"), "Newsletter": ("startsOn", "amount"), "Venue": ("place", "phone"),
    "Permit": ("startsOn", "place"), "Repair": ("company", "startsOn"), "Supplier": ("company", "phone"),
    "Parking": ("place", "amount"), "Canteen": ("priceCents", "amount"), "Trophy": ("startsOn", "place"),
    "Photo": ("startsOn", "place"), "Survey": ("startsOn", "amount"), "Meeting": ("place", "startsOn"),
    "Donation": ("company", "priceCents"), "Insurance": ("company", "startsOn"), "Certificate": ("startsOn", "amount"),
    "Visitor": ("company", "startsOn"), "Equipment": ("amount", "priceCents"), "Bus": ("phone", "amount"),
    "Announcement": ("startsOn", "place"),
}


def write(repo: Path, namespace: str, src: str, tests: str, tests_namespace: str, overview: str,
          fields: dict[str, list[str]], areas: Iterable[str] = AREAS) -> None:
    """Five files per area: the item, a list, an overview, and a test for each of the last two."""
    for area, extra in {**{a: AREAS[a] for a in areas}, **fields}.items():
        names = ("name", *extra)
        ns = f"{namespace}\\{area}"
        first, second = extra

        def item(n: int) -> str:
            return f"new {area}({', '.join(FIELDS[f][1][n] for f in names)})"

        def shown(n: int) -> str:
            line = ", ".join(FIELDS[f][2] for f in names)
            for f in names:
                value = FIELDS[f][1][n]
                day = re.search(r"(\d{4})-(\d\d)-(\d\d)", value)
                line = line.replace(f"{{$item->{f}->format('d-m-Y')}}", "-".join(reversed(day.groups())) if day else "")
                line = line.replace(f"{{$item->{f}}}", value.strip("'"))
            return line

        properties = "".join(f"        public readonly {FIELDS[f][0]} ${f},\n" for f in names)
        code = {
            f"{src}/{area}/{area}.php": f"""namespace {ns};

final class {area}
{{
    public function __construct(
{properties}    ) {{
    }}
}}
""",
            f"{src}/{area}/{area}List.php": f"""namespace {ns};

final class {area}List
{{
    /** @var list<{area}> */
    private array $items = [];

    public function add({area} $item): void
    {{
        $this->items[] = $item;
    }}

    /** @return list<{area}> sorted by {first} */
    public function all(): array
    {{
        $items = $this->items;
        usort($items, fn ({area} $a, {area} $b): int => $a->{first} <=> $b->{first});

        return $items;
    }}

    public function find(string $name): ?{area}
    {{
        foreach ($this->items as $item) {{
            if ($item->name === $name) {{
                return $item;
            }}
        }}

        return null;
    }}
}}
""",
            f"{src}/{area}/{area}{overview}.php": f"""namespace {ns};

final class {area}{overview}
{{
    public function __construct(private readonly {area}List $list)
    {{
    }}

    public function print(): string
    {{
        $text = '';
        foreach ($this->list->all() as $item) {{
            $text .= "{', '.join(FIELDS[f][2] for f in names)}\\n";
        }}

        return $text === '' ? "Nothing yet.\\n" : $text;
    }}
}}
""",
            f"{tests}/{area}/{area}ListTest.php": f"""namespace {tests_namespace}\\{area};

use {ns}\\{area};
use {ns}\\{area}List;
use PHPUnit\\Framework\\TestCase;

final class {area}ListTest extends TestCase
{{
    public function testFindsByName(): void
    {{
        $list = new {area}List();
        $list->add({item(0)});
        $list->add({item(1)});

        self::assertEquals({FIELDS[second][1][1]}, $list->find('South')?->{second});
        self::assertNull($list->find('West'));
    }}
}}
""",
            f"{tests}/{area}/{area}{overview}Test.php": f"""namespace {tests_namespace}\\{area};

use {ns}\\{area};
use {ns}\\{area}List;
use {ns}\\{area}{overview};
use PHPUnit\\Framework\\TestCase;

final class {area}{overview}Test extends TestCase
{{
    public function testPrintsOneLineEach(): void
    {{
        $list = new {area}List();
        self::assertSame("Nothing yet.\\n", (new {area}{overview}($list))->print());

        $list->add({item(1)});
        self::assertSame("{shown(1)}\\n", (new {area}{overview}($list))->print());
    }}
}}
""",
        }
        for path, text in code.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(HEAD + text)
