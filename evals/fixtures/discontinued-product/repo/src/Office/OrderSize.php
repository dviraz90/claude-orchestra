<?php

declare(strict_types=1);

namespace Shop\Office;

use Shop\Order\OrderList;

final class OrderSize
{
    public function __construct(private readonly OrderList $orders)
    {
    }

    /** Large orders go by van instead of by post. */
    public function isLarge(int $order): bool
    {
        return count($this->orders->numbers($order)) > 10;
    }
}
