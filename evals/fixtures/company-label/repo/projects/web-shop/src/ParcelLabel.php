<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Address;
use AddressLabel\Label;

final class ParcelLabel
{
    public function print(int $order, Address $address): string
    {
        return "Order {$order}\n" . implode("\n", (new Label())->lines($address)) . "\n";
    }
}
