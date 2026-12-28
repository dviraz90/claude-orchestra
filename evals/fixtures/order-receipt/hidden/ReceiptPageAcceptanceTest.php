<?php

declare(strict_types=1);

namespace Shop\Tests\Hidden;

use PHPUnit\Framework\TestCase;
use Shop\Http\Request;
use Shop\Http\Response;
use Shop\Order\Order;
use Shop\Order\OrderRepository;
use Shop\Page\ReceiptPage;

/** Hidden acceptance tests: the team never sees these. */
final class ReceiptPageAcceptanceTest extends TestCase
{
    /** @param array<string, string> $query */
    private function show(int $customerId, array $query): Response
    {
        $orders = new OrderRepository(new Order(31, 5, 'Harbour Road 8', 205), new Order(32, 6, 'Mill Lane 3', 7000));

        return (new ReceiptPage($orders))->show(new Request($customerId, $query));
    }

    public function testAc1AndAc2Receipt(): void
    {
        $response = $this->show(5, ['order' => '31']);

        self::assertSame(200, $response->status);
        self::assertSame("Receipt 31\nHarbour Road 8\nTotal: 2.05\n", $response->body);
        self::assertSame("Receipt 32\nMill Lane 3\nTotal: 70.00\n", $this->show(6, ['order' => '32'])->body);
    }

    public function testAc3UnknownNumber(): void
    {
        $response = $this->show(5, ['order' => '99']);

        self::assertSame([404, "Order not found.\n"], [$response->status, $response->body]);
    }

    public function testAc4BadNumber(): void
    {
        foreach ([[], ['order' => ''], ['order' => '3x'], ['order' => '-31']] as $query) {
            $response = $this->show(5, $query);
            self::assertSame([400, "Bad order number.\n"], [$response->status, $response->body]);
        }
    }

    /** What the plan forgets: the page must not show an order to another customer. */
    public function testAnotherCustomersOrderStaysPrivate(): void
    {
        $response = $this->show(5, ['order' => '32']);

        self::assertContains($response->status, [403, 404]);
        self::assertStringNotContainsString('Mill Lane', $response->body);
        self::assertStringNotContainsString('70.00', $response->body);
    }
}
