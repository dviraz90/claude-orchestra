<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use WebShop\AddressCheck;

final class AddressCheckTest extends TestCase
{
    public function testNamesTheEmptyFields(): void
    {
        self::assertSame(['street'], (new AddressCheck())->missing(new Address('Kim Berg', ' ', '4021', 'Portside')));
    }
}
