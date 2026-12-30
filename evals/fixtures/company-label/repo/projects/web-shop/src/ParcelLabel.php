<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Parcel;

final class ParcelLabel
{
    public function print(Parcel $parcel): string
    {
        return "Order {$parcel->order}\n{$parcel->label}\n";
    }
}
