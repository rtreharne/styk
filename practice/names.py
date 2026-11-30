"""The three-word names students appear under on sprint scoreboards: two adjectives and an animal.

Every word is kind or neutral, so that no combination can be taken as a remark about anyone.
"""

import secrets

from django.db import IntegrityError, transaction

from practice.models import SprintName

ADJECTIVES = """
Agile Airy Alert Amber Ample Ancient Arctic Autumn Azure Blithe Bold Bouncy Brave Breezy Bright Brisk Bronze
Bubbly Calm Candid Cheery Chirpy Clever Cobalt Copper Coral Cosmic Cosy Crimson Crisp Curious Dainty Dapper
Daring Dashing Dawn Deft Dewy Dusky Eager Earnest Electric Emerald Fabled Fancy Fearless Festive Fleet
Floral Fluent Frosty Gallant Gentle Gilded Glad Gleaming Golden Graceful Grand Hardy Hazel Hearty Honest
Humble Indigo Ivory Jade Jaunty Jolly Jovial Keen Kind Lilac Limber Lively Loyal Lucky Lunar Lush Maple
Marble Mellow Merry Mighty Minty Misty Modest Mossy Neat Nifty Nimble Noble Ochre Olive Opal Peppy Placid
Plucky Polar Polite Proud Quick Quiet Radiant Rapid Rosy Royal Ruby Russet Rustic Saffron Sandy Sapphire
Scarlet Serene Sharp Shiny Silent Silver Sleek Smart Snowy Solar Sparkly Speedy Spirited Spry Starry Steady
Stellar Stormy Sunny Swift Tawny Teal Thrifty Tidal Tidy Topaz Tranquil Trusty Twilight Upbeat Valiant
Velvet Verdant Violet Vivid Warm Whimsical Willing Windy Winsome Wise Witty Zany Zealous Zesty
""".split()
ANIMALS = """
Albatross Alpaca Antelope Armadillo Avocet Axolotl Badger Barbet Beaver Bison Bittern Bobcat Bongo Buffalo
Bumblebee Bunting Butterfly Camel Capybara Caracal Caribou Chameleon Cheetah Chinchilla Chipmunk Cormorant
Cougar Coyote Crane Cricket Curlew Cuttlefish Deer Dingo Dipper Dolphin Dormouse Dragonfly Dunlin Eagle
Echidna Egret Elephant Elk Emu Ermine Falcon Fennec Ferret Finch Firefly Flamingo Fox Gannet Gazelle Gecko
Gibbon Giraffe Goldfinch Gopher Grebe Grouse Guillemot Hamster Hare Harrier Hedgehog Heron Hippo Hornbill
Ibex Ibis Iguana Impala Jackdaw Jaguar Jay Jellyfish Jerboa Kestrel Kingfisher Kite Kiwi Koala Kudu Ladybird
Lapwing Lark Lemur Leopard Linnet Lion Lizard Llama Lobster Lynx Macaw Magpie Mallard Manatee Mandrill Marlin
Marmot Marten Meerkat Merlin Mink Mole Mongoose Moose Narwhal Newt Nightingale Nuthatch Ocelot Octopus Okapi
Orca Oriole Oryx Osprey Ostrich Otter Owl Panda Pangolin Panther Parrot Partridge Peacock Pelican Penguin
Peregrine Pheasant Pika Pipit Platypus Plover Porcupine Porpoise Possum Puffin Puma Quail Quokka Rabbit
Raccoon Raven Redshank Reindeer Robin Rook Salamander Salmon Sandpiper Seahorse Seal Serval Shearwater
Shrike Siskin Skylark Sloth Sparrow Squirrel Starling Stoat Stork Sturgeon Swallow Swan Swift Tamarin Tapir
Teal Tern Thrush Tiger Toucan Trout Turtle Vicuna Vole Wagtail Wallaby Walrus Warbler Waxwing Weasel Whale
Wolf Wolverine Wombat Woodpecker Wren Yak Zebra
""".split()


def three_words():
    first = secrets.choice(ADJECTIVES)
    second = secrets.choice([word for word in ADJECTIVES if word != first])
    return f"{first} {second} {secrets.choice([a for a in ANIMALS if a not in (first, second)])}"


def name_for(student):
    """The student's name, made the first time it is needed and the same ever after."""
    found = SprintName.objects.filter(student=student).first()
    while not found:
        try:
            with transaction.atomic():
                found = SprintName.objects.create(student=student, name=three_words())
        except IntegrityError:
            # Taken, or made for this student in the meantime.
            found = SprintName.objects.filter(student=student).first()
    return found.name
