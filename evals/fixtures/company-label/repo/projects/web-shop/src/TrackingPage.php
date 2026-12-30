<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Parcel;

final class TrackingPage
{
    public function print(Parcel $parcel, bool $delivered): string
    {
        $lines = explode("\n", $parcel->label);

        return "Order {$parcel->order} " . ($delivered ? 'was delivered' : 'is on its way') . ' to ' . end($lines) . "\n";
    }
}
