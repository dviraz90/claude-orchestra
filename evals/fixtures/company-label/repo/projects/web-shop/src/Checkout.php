<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Address;
use AddressLabel\Label;
use AddressLabel\Parcel;

final class Checkout
{
    public function send(int $order, Address $address): Parcel
    {
        return new Parcel($order, implode("\n", (new Label())->lines($address)));
    }
}
