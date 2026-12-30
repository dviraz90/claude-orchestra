<?php

declare(strict_types=1);

namespace AddressLabel\Tests;

use AddressLabel\Address;
use AddressLabel\Label;
use PHPUnit\Framework\TestCase;

final class CompanyLabelTest extends TestCase
{
    public function testTheCompanyIsUnderTheName(): void
    {
        self::assertSame(
            ['Kim Berg', 'Tall Ships Ltd', 'Harbour Road 8', '4021 Portside'],
            (new Label())->lines(new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside', 'Tall Ships Ltd')),
        );
    }
}
