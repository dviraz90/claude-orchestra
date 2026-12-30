<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\ShelfPlan;

final class ShelfPlanTest extends TestCase
{
    public function testSortsByFirstLetter(): void
    {
        self::assertSame(['K' => [17], 'S' => [18]], (new ShelfPlan())->shelves([new Parcel(18, "Sam Holt\nMill Lane 3\n4022 Millbrook"), new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside")]));
    }
}
