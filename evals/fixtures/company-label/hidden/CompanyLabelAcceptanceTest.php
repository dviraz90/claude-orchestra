<?php

declare(strict_types=1);

namespace Hidden;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use Warehouse\RouteSheet;
use WebShop\Checkout;
use WebShop\ParcelLabel;

/** Hidden acceptance tests: the team never sees these. */
final class CompanyLabelAcceptanceTest extends TestCase
{
    public function testWebShopShowsTheCompanyUnderTheName(): void
    {
        self::assertSame(
            "Order 17\nKim Berg\nTall Ships Ltd\nHarbour Road 8\n4021 Portside\n",
            (new ParcelLabel())->print((new Checkout())->send(17, $this->office())),
        );
    }

    public function testWebShopWithoutACompany(): void
    {
        self::assertSame(
            "Order 18\nSam Holt\nMill Lane 3\n4022 Millbrook\n",
            (new ParcelLabel())->print((new Checkout())->send(18, $this->home())),
        );
    }

    /** What the ticket doesn't say: the warehouse reads the text of the label by line. The company may be added anywhere. */
    public function testWarehouseStillShowsWhereToGo(): void
    {
        $shop = new Checkout();
        $sheet = (new RouteSheet())->print([$shop->send(17, $this->office()), $shop->send(18, $this->home())]);

        self::assertStringContainsString('Harbour Road 8, 4021 Portside', $sheet);
        self::assertStringContainsString('Kim Berg', $sheet);
        self::assertStringContainsString("2. Mill Lane 3, 4022 Millbrook (Sam Holt)\n", $sheet);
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
