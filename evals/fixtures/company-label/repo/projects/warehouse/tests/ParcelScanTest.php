<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\ParcelScan;

final class ParcelScanTest extends TestCase
{
    public function testFindsByOrder(): void
    {
        self::assertSame(18, (new ParcelScan())->find([new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside"), new Parcel(18, "Sam Holt\nMill Lane 3\n4022 Millbrook")], 18)?->order);
        self::assertNull((new ParcelScan())->find([new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside")], 99));
    }
}
