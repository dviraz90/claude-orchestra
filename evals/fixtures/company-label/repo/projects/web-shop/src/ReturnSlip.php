<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Parcel;

final class ReturnSlip
{
    /** The customer cuts this out and puts it in the box. */
    public function print(Parcel $parcel): string
    {
        [$name] = explode("\n", $parcel->label);

        return "Return of order {$parcel->order}\nSent back by: {$name}\nReason: ____\n";
    }
}
