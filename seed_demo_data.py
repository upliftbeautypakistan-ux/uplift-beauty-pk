"""Load a demo catalogue so the shop does not look empty before the client adds real products.

    python seed_demo_data.py

Safe to run more than once: existing products (matched by URL slug) are left alone.
Everything here is meant to be edited or deleted by the admin:
  * Products  -> Admin > Products (names, prices and stock are PLACEHOLDERS)
  * Slides    -> Admin > Hero Slides / Routine Images / Bundle Images
It also hides the old stock-photo demo products that earlier versions created.
No customer reviews or testimonials are created: those must come from real customers.
"""
from app import (app, db, Category, Product, ProductImage, HeroSlide, RoutineImage, BundleImage,
                 OrderItem, init_database)

IMG = '/static/images/demo/'
STOCK = 'https://images.unsplash.com/photo-{}?w=800&q=80&auto=format&fit=crop'
WIDE = 'https://images.unsplash.com/photo-{}?w=1600&q=80&auto=format&fit=crop'
TALL = 'https://images.unsplash.com/photo-{}?w=600&h=800&q=80&auto=format&fit=crop'
# Photos with a person: crop around the face so it stays in frame
WIDE_FACE = WIDE + '&crop=faces'
TALL_FACE = TALL + '&crop=faces'
# Free Unsplash photos (unsplash.com/license). The client can replace any of them from the admin panel.

# (name, slug, category slug, price, compare price, stock, featured, bestseller, main image, extra images, description)
PRODUCTS = [
    ('Vitamin C Face Wash', 'vitamin-c-face-wash', 'facewash', 1450, 1800, 60, True, True,
     IMG + 'vitamin-c-face-wash.jpg', [IMG + 'vitamin-c-sunset.jpg', IMG + 'vitamin-c-grass.jpg', IMG + 'vitamin-c-face-wash-2.jpg'],
     'A refreshing vitamin C face wash that makes you feel confident every day. '
     'Gently cleanses while helping your skin look brighter and more even.'),
    ('Sunscreen SPF 60', 'sunscreen-spf-60', 'sunscreen', 1650, 2000, 60, True, True,
     IMG + 'sunscreen-spf60.jpg', [IMG + 'sunscreen-spf60-back.jpg', IMG + 'bundle-trio.jpg'],
     'Your daily ultimate protection. A lightweight SPF 60 sunscreen with hyaluronic acid and ceramides '
     'that protects against sun damage without a heavy feel.'),
    ('Sunscreen SPF 60 Travel Size', 'sunscreen-spf-60-travel', 'sun-protection', 950, None, 40, False, False,
     IMG + 'sunscreen-spf60.jpg', [],
     'The same daily SPF 60 protection in a handy size for your bag. Perfect for reapplying on the go.'),
    ('Vitamin C Face Wash Duo', 'vitamin-c-face-wash-duo', 'bundles', 2700, 2900, 30, False, True,
     IMG + 'bundle-duo.jpg', [IMG + 'vitamin-c-duo.jpg', IMG + 'vitamin-c-grass-duo.jpg'],
     'Two Vitamin C Face Wash tubes at a better price. Keep one at home and one in your gym bag, or share with someone you love.'),
    ('Sunscreen Family Pack (3 Tubes)', 'sunscreen-family-pack', 'bundles', 4500, 4950, 20, True, False,
     IMG + 'bundle-trio.jpg', [],
     'Three tubes of Sunscreen SPF 60 for the whole family. Daily sun protection for everyone, at a saving.'),
    ('Day Care Combo: Face Wash + Sunscreen', 'day-care-combo', 'bundles', 2950, 3450, 25, False, False,
     STOCK.format('1748543668751-902d6461890d'), [IMG + 'vitamin-c-face-wash.jpg', IMG + 'sunscreen-spf60.jpg'],
     'The simplest morning routine: cleanse with Vitamin C Face Wash, then protect with Sunscreen SPF 60.'),
    ('Hydrating Hyaluronic Serum', 'hydrating-hyaluronic-serum', 'serum', 1900, 2300, 40, False, False,
     STOCK.format('1608571423902-eed4a5ad8108'), [],
     'A lightweight serum that draws moisture into the skin for a plump, dewy look. Suitable for all skin types.\n\n'
     'How to use: Apply 2-3 drops to clean, slightly damp skin before moisturizer.'),
    ('Brightening Day Cream', 'brightening-day-cream', 'cream', 1750, 2100, 35, False, False,
     STOCK.format('1632127579802-ff69469091a4'), [],
     'A soft day cream that hydrates and helps even out skin tone. Follow with sunscreen in the morning.'),
    ('Daily Hydrating Moisturizer', 'daily-hydrating-moisturizer', 'moisturizer', 1500, None, 50, False, False,
     STOCK.format('1748543668687-624e058c367c'), [],
     'An everyday moisturizer that keeps skin comfortable and hydrated without feeling greasy.'),
    ('Niacinamide Pore Serum', 'niacinamide-pore-serum', 'oily-skin-pores', 1850, 2200, 40, False, False,
     STOCK.format('1748543668699-a8a9398e9161'), [],
     'Helps control excess oil and the look of enlarged pores for a smoother, more balanced complexion.'),
    ('Barrier Repair Night Cream', 'barrier-repair-night-cream', 'dry-skin-barrier-repair', 2100, 2500, 0, False, False,
     STOCK.format('1694147185194-f91cd8a50680'), [],
     'A rich overnight cream that comforts dry skin and supports the skin barrier while you sleep.'),
    ('Renewal Night Serum', 'renewal-night-serum', 'healthy-aging', 2400, 2800, 25, False, False,
     STOCK.format('1619451427882-6aaaded0cc61'), [],
     'A night serum for smoother-looking, more radiant skin. Start 2-3 nights a week and always use sunscreen in the day.'),
    ('Clear Skin Spot Gel', 'clear-skin-spot-gel', 'acne-blemishes', 1200, None, 45, False, False,
     STOCK.format('1748543669178-efd3de4e64e0'), [],
     'A light gel for targeted use on blemishes. Apply a thin layer on affected areas once or twice a day.'),
]

# Extra product details shown in the product page tabs and card badges (filled only when empty)
DETAILS = {
    'vitamin-c-face-wash': {
        'badge': 'Best Seller',
        'benefits': 'Brightens and adds radiance to the skin\nKeeps skin smooth and hydrated\nHelps fade dark spots and pigmentation',
        'how_to_use': 'Wet your face, massage a small amount in circular motions for 30-60 seconds, then rinse well.\nUse morning and night. Follow with sunscreen in the morning.',
    },
    'sunscreen-spf-60': {
        'badge': 'Best Seller',
        'benefits': 'High SPF 60 daily protection\nLightweight, non-heavy feel\nWith hyaluronic acid and ceramides for hydration',
        'how_to_use': 'Apply generously to face and neck 15 minutes before sun exposure.\nReapply every 2-3 hours when outdoors, and after sweating or washing your face.',
        'ingredients': ('Aqua, Cyclopentasiloxane, C12-15 Alkyl Benzoate, Ethylhexyl Methoxycinnamate, Hyaluronic Acid, Ceramides, '
                        'Arachidyl Alcohol, Behenyl Alcohol, Arachidyl Glucoside, Cetearyl Alcohol, Dicetyl Phosphate, Ceteth-10 Phosphate, '
                        'Titanium Dioxide, Aluminum Hydroxide, Stearic Acid, Glyceryl Stearate SE, VP/Eicosene Copolymer, Polysorbate 20, '
                        'Butyl Methoxydibenzoylmethane, Bis-Ethylhexyloxyphenol Methoxyphenyl Triazine, Phenoxyethanol, Ethylhexylglycerin, '
                        'Tocopheryl Acetate, Disodium EDTA'),
    },
    'sunscreen-spf-60-travel': {'badge': 'New'},
    'renewal-night-serum': {'badge': 'New'},
}

HERO = [  # (image, title, subtitle)
    (WIDE_FACE.format('1667842762023-1ca62db32bd1'), 'Glow Starts Here', 'Gentle skincare for everyday confidence'),
    (IMG + 'vitamin-c-sunset.jpg', 'Vitamin C Face Wash', 'For brighter, smoother skin'),
    (WIDE_FACE.format('1661346376364-706a9eac60ab'), 'Simple Routine, Real Results', 'Cleanse, protect, hydrate'),
]
ROUTINE = [  # (image, title, link)
    (TALL_FACE.format('1584516150884-72a69e316970'), 'Cleanse', '/collection/facewash'),
    (TALL.format('1591574332503-152c5b4b65bf'), 'Protect', '/collection/sunscreen'),
    (TALL.format('1633423411797-9a7317784d2b'), 'Treat', '/collection/serum'),
    (TALL.format('1608068811588-3a67006b7489'), 'Hydrate', '/collection/moisturizer'),
]
BUNDLES = [
    (STOCK.format('1748543668676-ea8241cb3886'), 'Vitamin C Face Wash Duo', 'Two face washes, one better price.', 2700, 2900),
    (STOCK.format('1748543668709-793b38a2810d'), 'Sunscreen Family Pack', 'Three tubes of SPF 60 for everyone at home.', 4500, 4950),
    (STOCK.format('1748543668646-e81cda0890f3'), 'Day Care Combo', 'Face Wash + Sunscreen: your simple morning routine.', 2950, 3450),
]
FEATURE_IMAGE = WIDE_FACE.format('1712482937619-fae0a585ad27')
# Image URLs used by earlier versions of this script: safe to replace because the admin never chose them
OLD_DEMO_IMAGES = (IMG, 'images.unsplash.com/photo-1617897903246', 'images.unsplash.com/photo-1601049541289',
                   'images.unsplash.com/photo-1629198688000', 'images.unsplash.com/photo-1612817288484',
                   'images.unsplash.com/photo-1567721913486', 'images.unsplash.com/photo-1608571423902-eed4a5ad8108?w=800&q=80',
                   'images.unsplash.com/photo-1631729371254', 'images.unsplash.com/photo-1512290923902',
                   # model photos from an earlier version (replaced with product/texture shots)
                   'photo-1728727217834', 'photo-1728727267814', 'photo-1728727187824', 'photo-1707303674302',
                   'photo-1578570217121', 'photo-1573461160327', 'photo-1530177150700',
                   # texture-only versions used briefly as hero/cleanse/feature
                   '1748543668751-902d6461890d?w=1600', '1748543668687-624e058c367c?w=1600',
                   'photo-1584961503022', '1748543669178-efd3de4e64e0?w=1600')


def is_old_demo(url):
    return bool(url) and any(marker in url for marker in OLD_DEMO_IMAGES)


OLD_DEMO_SLUGS = ['vitamin-c-brightening-serum', 'hydrating-gel-moisturizer', 'gentle-cleansing-facewash']


def run():
    init_database()  # makes sure categories and tables exist
    with app.app_context():
        # 1) Retire the old stock-photo demo products (deleted if never ordered, otherwise hidden)
        for slug in OLD_DEMO_SLUGS:
            old = Product.query.filter_by(slug=slug).first()
            if not old:
                continue
            if OrderItem.query.filter_by(product_id=old.id).first():
                old.is_active = False
            else:
                ProductImage.query.filter_by(product_id=old.id).delete()
                db.session.delete(old)
        for slide in HeroSlide.query.all():
            if 'images.unsplash.com' in (slide.image_url or ''):
                db.session.delete(slide)
        db.session.commit()

        # 2) Products
        added = 0
        for (name, slug, cat_slug, price, compare, stock, featured, bestseller, image, extras, description) in PRODUCTS:
            if Product.query.filter_by(slug=slug).first():
                continue
            category = Category.query.filter_by(slug=cat_slug).first()
            product = Product(name=name, slug=slug, description=description, price=price, compare_price=compare,
                              image_url=image, stock_quantity=stock, is_featured=featured, is_bestseller=bestseller,
                              is_active=True, category_id=category.id if category else None)
            db.session.add(product)
            db.session.flush()
            for order, url in enumerate(extras, 1):  # main image is already product.image_url
                db.session.add(ProductImage(product_id=product.id, image_url=url, order=order))
            added += 1

        # 3) Home page sections. Filled when empty, or refreshed when they still hold
        #    this script's older demo images. Anything the admin uploaded is left alone.
        def refresh(model):
            rows = model.query.all()
            if rows and all(is_old_demo(r.image_url) for r in rows):
                for r in rows:
                    db.session.delete(r)
                db.session.flush()
        refresh(HeroSlide)
        refresh(RoutineImage)
        refresh(BundleImage)
        for product in Product.query.all():
            fresh = next((p[8] for p in PRODUCTS if p[1] == product.slug), None)
            if fresh and is_old_demo(product.image_url) and not fresh.startswith(IMG):
                product.image_url = fresh
        from app import EditableContent
        feature = EditableContent.query.filter_by(section='content', key='feature_image_url').first()
        if feature is None:
            db.session.add(EditableContent(section='content', key='feature_image_url', value=FEATURE_IMAGE, content_type='image'))
        elif not feature.value or is_old_demo(feature.value):
            feature.value = FEATURE_IMAGE
        if not EditableContent.query.filter_by(section='content', key='shopall_image_url').first():
            db.session.add(EditableContent(section='content', key='shopall_image_url', content_type='image',
                                           value=STOCK.format('1586220742613-b731f66f7743')))

        if HeroSlide.query.count() == 0:
            for order, (url, title, subtitle) in enumerate(HERO, 1):
                db.session.add(HeroSlide(image_url=url, title=title, subtitle=subtitle, order=order, is_active=True))
        if RoutineImage.query.count() == 0:
            for order, (url, title, link) in enumerate(ROUTINE, 1):
                db.session.add(RoutineImage(image_url=url, title=title, order=order, link_url=link))
        else:  # older demo routine cards: add titles/links if they have none
            for url, title, link in ROUTINE:
                for card in RoutineImage.query.filter_by(image_url=url).all():
                    if not card.link_url:
                        card.link_url, card.title = link, title

        # Product page tabs and badges (never overwrite what the admin already wrote)
        for slug, fields in DETAILS.items():
            product = Product.query.filter_by(slug=slug).first()
            if product:
                for field, value in fields.items():
                    if not getattr(product, field):
                        setattr(product, field, value)
        if BundleImage.query.count() == 0:
            for order, (url, title, description, price, compare) in enumerate(BUNDLES, 1):
                db.session.add(BundleImage(image_url=url, title=title, description=description, price=price,
                                           compare_price=compare, order=order, is_active=True))
        db.session.commit()
        print(f'Demo data ready: {added} products added, {Product.query.filter_by(is_active=True).count()} active products in total.')
        print('Remember: names, prices and stock are placeholders. Edit them in Admin > Products.')


if __name__ == '__main__':
    run()
