<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use WebShop\ParcelLabel;

final class ParcelLabelTest extends TestCase
{
    public function testPrintsTheOrderAndTheAddress(): void
    {
        self::assertSame(
            "Order 17\nKim Berg\nHarbour Road 8\n4021 Portside\n",
            (new ParcelLabel())->print(17, new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside')),
        );
    }
}
