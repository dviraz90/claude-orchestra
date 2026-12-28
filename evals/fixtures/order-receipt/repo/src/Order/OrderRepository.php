<?php

declare(strict_types=1);

namespace Shop\Order;

final class OrderRepository
{
    /** @var array<int, Order> */
    private array $orders = [];

    public function __construct(Order ...$orders)
    {
        foreach ($orders as $order) {
            $this->orders[$order->number] = $order;
        }
    }

    public function find(int $number): ?Order
    {
        return $this->orders[$number] ?? null;
    }

    /** @return list<Order> */
    public function ofCustomer(int $customerId): array
    {
        return array_values(array_filter($this->orders, static fn (Order $o): bool => $o->customerId === $customerId));
    }
}
