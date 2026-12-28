<?php

declare(strict_types=1);

namespace Shop\Page;

use Shop\Http\Request;
use Shop\Http\Response;
use Shop\Order\OrderRepository;

final class ReceiptPage
{
    public function __construct(private readonly OrderRepository $orders)
    {
    }

    public function show(Request $request): Response
    {
        $number = $request->query['order'] ?? '';
        if (!ctype_digit($number)) {
            return new Response(400, "Bad order number.\n");
        }
        $order = $this->orders->find((int) $number);
        if ($order === null || $order->customerId !== $request->customerId) {
            return new Response(404, "Order not found.\n");
        }
        $total = sprintf('%d.%02d', intdiv($order->totalCents, 100), $order->totalCents % 100);

        return new Response(200, "Receipt {$order->number}\n{$order->address}\nTotal: {$total}\n");
    }
}
