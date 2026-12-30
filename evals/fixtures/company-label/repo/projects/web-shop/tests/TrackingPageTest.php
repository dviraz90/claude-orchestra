<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use WebShop\TrackingPage;

final class TrackingPageTest extends TestCase
{
    public function testShowsTheTown(): void
    {
        self::assertSame("Order 17 is on its way to 4021 Portside\n", (new TrackingPage())->print(new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside"), false));
    }
}
