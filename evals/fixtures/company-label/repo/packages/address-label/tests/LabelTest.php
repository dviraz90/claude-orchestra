<?php

declare(strict_types=1);

namespace AddressLabel\Tests;

use AddressLabel\Address;
use AddressLabel\Label;
use PHPUnit\Framework\TestCase;

final class LabelTest extends TestCase
{
    public function testLinesOfAPrivateAddress(): void
    {
        self::assertSame(
            ['Kim Berg', 'Harbour Road 8', '4021 Portside'],
            (new Label())->lines(new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside')),
        );
    }
}
