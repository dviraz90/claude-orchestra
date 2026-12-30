<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use WebShop\DeliveryCost;

final class DeliveryCostTest extends TestCase
{
    public function testIslandsCostMore(): void
    {
        self::assertSame(495, (new DeliveryCost())->cents(new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside')));
        self::assertSame(1250, (new DeliveryCost())->cents(new Address('Kim Berg', 'Pier 1', '9001', 'Gull Island')));
    }
}
