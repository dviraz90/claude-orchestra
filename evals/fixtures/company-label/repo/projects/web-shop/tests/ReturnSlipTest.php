<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use WebShop\ReturnSlip;

final class ReturnSlipTest extends TestCase
{
    public function testNamesTheSender(): void
    {
        self::assertSame("Return of order 17\nSent back by: Kim Berg\nReason: ____\n", (new ReturnSlip())->print(new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside")));
    }
}
