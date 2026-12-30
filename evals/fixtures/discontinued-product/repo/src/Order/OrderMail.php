<?php

declare(strict_types=1);

namespace Shop\Order;

final class OrderMail
{
    public function __construct(private readonly OrderList $orders)
    {
    }

    public function print(int $order): string
    {
        return "Thank you! We got order {$order} with " . count($this->orders->numbers($order)) . " products.\n";
    }
}
