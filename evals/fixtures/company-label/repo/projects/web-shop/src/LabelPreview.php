<?php

declare(strict_types=1);

namespace WebShop;

use AddressLabel\Address;
use AddressLabel\Label;

final class LabelPreview
{
    /** The label as the customer sees it before paying. */
    public function html(Address $address): string
    {
        return '<p>' . implode('<br>', array_map(htmlspecialchars(...), (new Label())->lines($address))) . '</p>';
    }
}
