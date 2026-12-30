<?php

declare(strict_types=1);

namespace Shop\Order;

final class OrderList
{
    /** @var array<int, list<string>> the product numbers of each order */
    private array $orders = [];

    /** @param list<string> $numbers */
    public function add(int $order, array $numbers): void
    {
        $this->orders[$order] = $numbers;
    }

    /** @return list<string> */
    public function numbers(int $order): array
    {
        return $this->orders[$order] ?? [];
    }

    /** @return list<string> what others ordered together with this product */
    public function boughtWith(string $number): array
    {
        $found = [];
        foreach ($this->orders as $numbers) {
            if (in_array($number, $numbers, true)) {
                array_push($found, ...array_diff($numbers, [$number]));
            }
        }

        return array_values(array_unique($found));
    }
}
