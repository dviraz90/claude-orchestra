<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\TownCount;

final class TownCountTest extends TestCase
{
    public function testCountsByTown(): void
    {
        self::assertSame(['4021 Portside' => 2, '4022 Millbrook' => 1], (new TownCount())->count([new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside"), new Parcel(18, "Sam Holt\nMill Lane 3\n4022 Millbrook"), new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside")]));
    }
}
