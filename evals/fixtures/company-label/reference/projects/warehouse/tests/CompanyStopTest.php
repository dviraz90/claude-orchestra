<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\RouteSheet;

final class CompanyStopTest extends TestCase
{
    public function testTheDriverStillSeesStreetAndTown(): void
    {
        self::assertSame(
            "1. Harbour Road 8, 4021 Portside (Kim Berg)\n",
            (new RouteSheet())->print([new Parcel(17, "Kim Berg\nTall Ships Ltd\nHarbour Road 8\n4021 Portside")]),
        );
    }
}
