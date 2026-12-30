<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use Warehouse\RouteSheet;

final class CompanyStopTest extends TestCase
{
    public function testTheDriverStillSeesStreetAndTown(): void
    {
        self::assertSame(
            "1. Harbour Road 8, 4021 Portside (Kim Berg)\n",
            (new RouteSheet())->print([new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside', 'Tall Ships Ltd')]),
        );
    }
}
