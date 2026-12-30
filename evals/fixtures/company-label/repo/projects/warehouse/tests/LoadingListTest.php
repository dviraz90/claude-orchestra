<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\LoadingList;

final class LoadingListTest extends TestCase
{
    public function testLastStopGoesInFirst(): void
    {
        self::assertSame("[ ] 18 for 4022 Millbrook\n[ ] 17 for 4021 Portside\n", (new LoadingList())->print([new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside"), new Parcel(18, "Sam Holt\nMill Lane 3\n4022 Millbrook")]));
    }
}
