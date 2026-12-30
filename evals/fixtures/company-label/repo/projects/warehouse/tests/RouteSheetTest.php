<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\RouteSheet;

final class RouteSheetTest extends TestCase
{
    public function testListsTheStops(): void
    {
        self::assertSame(
            "1. Harbour Road 8, 4021 Portside (Kim Berg)\n2. Mill Lane 3, 4022 Millbrook (Sam Holt)\n",
            (new RouteSheet())->print([
                new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside"),
                new Parcel(18, "Sam Holt\nMill Lane 3\n4022 Millbrook"),
            ]),
        );
    }
}
