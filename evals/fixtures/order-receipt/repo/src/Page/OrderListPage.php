<?php

declare(strict_types=1);

namespace Shop\Page;

use Shop\Http\Request;
use Shop\Http\Response;
use Shop\Order\OrderRepository;

final class OrderListPage
{
    public function __construct(private readonly OrderRepository $orders)
    {
    }

    public function show(Request $request): Response
    {
        $body = '';
        foreach ($this->orders->ofCustomer($request->customerId) as $order) {
            $body .= "Order {$order->number}\n";
        }

        return new Response(200, $body);
    }
}
