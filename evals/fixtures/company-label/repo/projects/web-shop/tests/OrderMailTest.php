<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use WebShop\OrderMail;

final class OrderMailTest extends TestCase
{
    public function testShowsTheAddress(): void
    {
        self::assertSame("Dear Kim Berg,\n\nWe send order 17 to:\nKim Berg\nHarbour Road 8\n4021 Portside\n", (new OrderMail())->print(17, new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside')));
    }
}
