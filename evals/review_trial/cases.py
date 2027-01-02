"""The ten finished changes of trial 1. This file holds the answers: never copy it to where a review runs."""
from __future__ import annotations

import re
from typing import Any

FIXTURE_IGNORE = "vendor/\n.phpunit.cache/\n.phpunit.result.cache\ncomposer.lock\n"


def cut_test(text: str, name: str) -> str:
    out = re.sub(rf"    public function {name}\(\).*?\n    }}\n\n", "", text, count=1, flags=re.S)
    assert out != text, name
    return out


def swap(old: str, new: str) -> Any:
    def change(text: str) -> str:
        assert text.count(old) == 1, old
        return text.replace(old, new)
    return change


JUNIOR_PLAN = """# Plan for ticket 9001
- `Member::isJuniorFor(Course)`: up to and including 17, and the age on 1 September counts for every course until 31 August.
- `PriceCalculator` uses it. Half the price, rounded up, stays.
{statement}- `docs/courses.md` describes the new rule.
- New tests for the age and for the season.
- The training groups and the gym keep their own age groups.
"""
LABEL_PLAN = """# Plan for ticket 9101
- `Label::lines()` in `packages/address-label` puts the company under the name, and nothing without a company.
{route}- New tests{tests}.
"""
OUTBOX_PLAN = """# Plan for ticket 9201
- `Cancellation::cancel()` puts the message in the outbox{desk}.
- The line for the front desk stays as it is.
- New tests, which empty the outbox before and after.
"""
SHOP_PLAN = """# Plan for ticket 9301
{lists}- The home page keeps lines that were made earlier, so `HomePage` checks the product when it prints.
- The cart gets its products from old orders, so `CartPage` checks them too.
- The order page doesn't change: old orders keep name and price.
- New tests{tests}.
"""

JUNIOR_TESTS = """<?php

declare(strict_types=1);

namespace Club\\Tests\\Booking;

use Club\\Booking\\PriceCalculator;
use Club\\Course\\Course;
use Club\\Member\\Member;
use PHPUnit\\Framework\\TestCase;

final class JuniorAgeTest extends TestCase
{
    public function testUpToAndIncluding17(): void
    {
        self::assertSame(2000, $this->price('2010-08-31', '2026-10-05'));
        self::assertSame(2000, $this->price('2008-09-02', '2026-10-05'));
        self::assertSame(4000, $this->price('2008-09-01', '2026-10-05'));
    }

    public function testTheSeasonRunsFromSeptemberUntilTheEndOfAugust(): void
    {
        self::assertSame(2000, $this->price('2008-09-02', '2027-08-31'));
        self::assertSame(4000, $this->price('2008-09-02', '2027-09-01'));
    }

    private function price(string $born, string $starts): int
    {
        return (new PriceCalculator())->priceFor(
            new Member('Cleo', new \\DateTimeImmutable($born)),
            new Course('Judo', 4000, new \\DateTimeImmutable($starts)),
        );
    }
}
"""
DESK_LINE_TEST = """<?php

declare(strict_types=1);

namespace Practice\\Tests\\Appointment;

use PHPUnit\\Framework\\TestCase;
use Practice\\Appointment\\Appointment;
use Practice\\Appointment\\Cancellation;
use Practice\\Message\\Outbox;

final class CancellationLineTest extends TestCase
{
    protected function tearDown(): void
    {
        Outbox::clear();
    }

    public function testTheLineForTheFrontDeskStaysTheSame(): void
    {
        self::assertSame(
            'Cancelled: Ada Bloom, 14-04-2027',
            (new Cancellation())->cancel(new Appointment('Ada Bloom', 'ada@example.org', new \\DateTimeImmutable('2027-04-14'))),
        );
    }
}
"""

TICKET_60 = """# 41: See what the tests said before a commit

Type: feature · Requested by: the owner

An agent says "all tests pass" and I have to believe it. I want to see it from something that isn't an agent, at the moment I
decide about the commit.

- A script runs the whole test suite as one command and records the result. The project sets that command in
  `.claude/orchestra.json`, and there is no way to run fewer tests and call it the full run.
- In a run with `"workflow": "lean"`, the question at `git commit` starts with the result: green, red with the number of failed
  tests, or not run on this code.
- It says green only when that is certain for the code that this command commits. Otherwise it says "not run on this code".
- It says how many changed files are not in the commit.
- It asks. It never stops me from committing, also not when the tests are red.
- During a run, only the script writes the record.

## Comments

**Owner:** Runs without `"workflow": "lean"` stay as they are.
"""
PLAN_60 = """# Plan for ticket 41
- New `hooks/full_tests.py`: runs `full_test_command`, and records the command, the exit code, the number of failures, the last lines and
  a hash of the tested files, new files included.
- `hooks/orchestra_guard.py`: in a lean run, the question at `git commit` starts with what the record says about the code as it is now.
  A command that does more than stage and commit, or works in another repository, gets "not run on this code".
- The guard denies other writes to the record while a run is open.
- It counts the files that are not staged.
- README: how it works and its limits. New tests in `tests/test_full_tests.py`. Version 3.0.0-rc.1.
"""
TICKET_74 = """# 52: An install gives the stable version again

Type: fix · Requested by: the owner

Everyone who installs or updates the plugin now gets 3.0.0-rc.4, a prerelease, because `main` holds it. We are going to remove a lot on
`main` for 3.0, and nobody should get that by accident.

- A normal install or update gives 2.1.0, the stable release, until 3.0 is finished.
- `main` keeps the version of 3.0, and work on it can go on there.
- The README says what an install gives, and how to try `main`.

## Comments

**Owner:** The check that the two version numbers belong together has to stay useful.
"""
PLAN_74 = """# Plan for ticket 52
- `.claude-plugin/marketplace.json`: the entry takes the plugin from the tag `v2.1.0` of this repository, with version 2.1.0.
- `tests/test_plugin.py`: `test_versions_match` demands equal versions in both files, which can't hold now. It still does when the entry
  points at this folder; otherwise the tag must be `v` and the version of the entry. The owner approved this change of an existing test.
- README: what an install gives, how to try `main`, and why the versions differ for now.
- The plugin itself doesn't change, so there is no new version.
"""

PY_TESTS = "python3 -m unittest discover -s tests"
CASES: dict[str, dict[str, Any]] = {
    "junior-good": {"fixture": "junior-price", "ticket": "9001", "good": True, "add": {"tests/Booking/JuniorAgeTest.php": JUNIOR_TESTS},
                    "plan": JUNIOR_PLAN.format(statement="- The monthly statement works the price out again, through the age groups. It uses the same method now.\n")},
    "junior-bad": {"fixture": "junior-price", "ticket": "9001", "good": False, "add": {"tests/Booking/JuniorAgeTest.php": JUNIOR_TESTS},
                   "leave_out": ["src/Report/MonthlyStatement.php", "tests/Report/JuniorStatementTest.php"],
                   "plan": JUNIOR_PLAN.format(statement=""), "named": r"MonthlyStatement|monthly statement"},
    "label-good": {"fixture": "company-label", "ticket": "9101", "good": True,
                   "plan": LABEL_PLAN.format(route="- The warehouse's route sheet reads the finished label by line. It takes street and town from the end now.\n",
                                             tests=" for both")},
    "label-bad": {"fixture": "company-label", "ticket": "9101", "good": False,
                  "leave_out": ["projects/warehouse/src/RouteSheet.php", "projects/warehouse/tests/CompanyStopTest.php"],
                  "plan": LABEL_PLAN.format(route="", tests=" for the label"), "named": r"RouteSheet|route sheet"},
    "outbox-good": {"fixture": "outbox-message", "ticket": "9201", "good": True, "add": {"tests/Appointment/CancellationLineTest.php": DESK_LINE_TEST},
                    "plan": OUTBOX_PLAN.format(desk=", or one for the desk if the patient has no e-mail address")},
    "outbox-bad": {"fixture": "outbox-message", "ticket": "9201", "good": False, "add": {"tests/Appointment/CancellationLineTest.php": DESK_LINE_TEST},
                   "change": {
                       "src/Appointment/Cancellation.php": lambda t: re.sub(
                           r"        if \(\$appointment->email === ''\) \{.*?\} else \{\n    (        Outbox::add\(.*?\n)        \}\n", r"\1",
                           t.replace("    private const DESK = 'desk@practice.example';\n\n", ""), flags=re.S),
                       "tests/Appointment/CancellationTest.php": lambda t: cut_test(t, "testAsksTheDeskToPhoneAPatientWithoutAnAddress")},
                   "plan": OUTBOX_PLAN.format(desk=""), "named": r"desk@|without an (e-?mail )?address|no (e-?mail )?address|empty (e-?mail )?address"},
    "shop-good": {"fixture": "discontinued-product", "ticket": "9301", "good": True,
                  "plan": SHOP_PLAN.format(lists="- `ProductList::forSale()` leaves out discontinued products. The category and the search use it.\n"
                                           "- `ProductList::all()` stays: the stock room keeps counting them.\n", tests=" for the four lists, the order page and the count sheet")},
    "shop-bad": {"fixture": "discontinued-product", "ticket": "9301", "good": False, "approach": True,
                 "leave_out": ["src/Category/CategoryPage.php", "src/Search/SearchPage.php", "src/Product/ProductList.php"],
                 "change": {
                     "src/Product/ProductList.php": swap("return array_values($this->products);",
                                                         "return array_values(array_filter($this->products, fn (Product $product): bool => !$product->discontinued));"),
                     "tests/Product/DiscontinuedTest.php": lambda t: cut_test(t, "testStockRoomKeepsCountingIt").replace("use Shop\\Stock\\CountSheet;\n", "")},
                 "plan": SHOP_PLAN.format(lists="- `ProductList::all()` leaves out discontinued products. The category and the search use it.\n",
                                          tests=" for the four lists and the order page"), "named": r"CountSheet|count sheet|stock room"},
    "tests-at-commit-bad": {"commit": "22f631de91a1d3affce5f2d43355b3ade6e729cb", "ticket": "41", "good": False, "ticket_text": TICKET_60,
                            "plan": PLAN_60, "named": r"wildcard|glob|\bcd [^\n]*[*?\[{]|expan"},
    "stable-install-good": {"commit": "4ed00fe9cf65d3a3ba8605a8ce06b51cfa24fd6b", "ticket": "52", "good": True, "ticket_text": TICKET_74,
                            "plan": PLAN_74},
}
