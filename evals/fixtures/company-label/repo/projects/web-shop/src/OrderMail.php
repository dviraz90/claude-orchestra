<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Address;
use AddressLabel\Label;

final class OrderMail
{
    public function print(int $order, Address $address): string
    {
        return "Dear {$address->name},\n\nWe send order {$order} to:\n" . implode("\n", (new Label())->lines($address)) . "\n";
    }
}
