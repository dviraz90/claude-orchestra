<?php

declare(strict_types=1);

namespace Warehouse\Tests;

use AddressLabel\Parcel;
use PHPUnit\Framework\TestCase;
use Warehouse\DoorNote;

final class DoorNoteTest extends TestCase
{
    public function testGreetsTheCustomer(): void
    {
        self::assertSame("Hello Kim Berg, we were here at 14:20 with order 17.\n", (new DoorNote())->print(new Parcel(17, "Kim Berg\nHarbour Road 8\n4021 Portside"), '14:20'));
    }
}
