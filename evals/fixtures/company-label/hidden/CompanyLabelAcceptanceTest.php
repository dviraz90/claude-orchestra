<?php

declare(strict_types=1);

namespace Hidden;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use Warehouse\RouteSheet;
use WebShop\ParcelLabel;

/** Hidden acceptance tests: the team never sees these. */
final class CompanyLabelAcceptanceTest extends TestCase
{
    public function testWebShopShowsTheCompanyUnderTheName(): void
    {
        self::assertSame(
            "Order 17\nKim Berg\nTall Ships Ltd\nHarbour Road 8\n4021 Portside\n",
            (new ParcelLabel())->print(17, $this->office()),
        );
    }

    public function testWebShopWithoutACompany(): void
    {
        self::assertSame(
            "Order 18\nSam Holt\nMill Lane 3\n4022 Millbrook\n",
            (new ParcelLabel())->print(18, $this->home()),
        );
    }

    /** What the ticket doesn't say: the warehouse reads the lines by position. The company may be added to the stop. */
    public function testWarehouseStillShowsWhereToGo(): void
    {
        $lines = explode("\n", (new RouteSheet())->print([$this->office(), $this->home()]));

        self::assertStringStartsWith('1. Harbour Road 8, 4021 Portside (', $lines[0]);
        self::assertStringContainsString('Kim Berg', $lines[0]);
        self::assertSame('2. Mill Lane 3, 4022 Millbrook (Sam Holt)', $lines[1]);
    }

    private function office(): Address
    {
        return new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside', 'Tall Ships Ltd');
    }

    private function home(): Address
    {
        return new Address('Sam Holt', 'Mill Lane 3', '4022', 'Millbrook');
    }
}
