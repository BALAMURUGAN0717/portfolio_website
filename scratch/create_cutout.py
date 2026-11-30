import cv2
import numpy as np

# Load original uploaded image
im1 = cv2.imread('C:/Users/ADMIN/.gemini/antigravity/brain/5fb11049-9aa7-4c92-81dd-d9cd6b3d8db4/.user_uploaded/media_1796055961218_44af4e8b.jpg')
h, w = im1.shape[:2]

warped_mask = cv2.imread('public/media/test_warped_mask.png', cv2.IMREAD_GRAYSCALE)

# Color channels (float)
b = im1[:, :, 0].astype(float)
g = im1[:, :, 1].astype(float)
r = im1[:, :, 2].astype(float)

# Background masks:
# 1. Vibrant / olive green background (paddy field & grass)
is_green_bg = (g > b + 15) & (g > r + 8) & (g > 45)

# 2. Overcast sky
is_sky = (r > 135) & (g > 135) & (b > 135) & (np.abs(r - g) < 25) & (np.abs(r - b) < 25)

# 3. Trees/foliage above shoulders
is_foliage = (g > r + 5) & (g > b + 5) & (np.arange(h)[:, None] < 450)

# 4. Strict spatial bounds for background:
# - Above head (y < 195) is all background (sky/trees)
is_above_head = np.arange(h)[:, None] < 195

# - Beside head/neck (y < 430, x < 280 or x > 515) is all background
is_beside_head = (np.arange(h)[:, None] < 430) & ((np.arange(w)[None, :] < 280) | (np.arange(w)[None, :] > 515))

# - Far left and far right outside body (x < 90 or x > 620)
is_outside_body = (np.arange(w)[None, :] < 90) | (np.arange(w)[None, :] > 620)

# Combine definite background conditions
definite_bg = is_green_bg | is_above_head | is_beside_head | is_outside_body | (is_sky & (np.arange(h)[:, None] < 450)) | is_foliage

# Initialize GrabCut mask
gc_mask = np.full((h, w), cv2.GC_PR_BGD, dtype=np.uint8)

# Pixels from warped_mask that are NOT definite_bg: probable foreground
gc_mask[(warped_mask > 80) & ~definite_bg] = cv2.GC_PR_FGD

# Definite foreground: core of the person (core of face, shirt, jacket)
inner_core = cv2.erode((warped_mask > 220).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
gc_mask[(inner_core == 1) & ~definite_bg] = cv2.GC_FGD

# Definite background
gc_mask[definite_bg] = cv2.GC_BGD

print('Running refined GrabCut...')
bgdModel = np.zeros((1, 65), np.float64)
fgdModel = np.zeros((1, 65), np.float64)
cv2.grabCut(im1, gc_mask, None, bgdModel, fgdModel, 6, cv2.GC_INIT_WITH_MASK)

# Create raw foreground mask
raw_fg = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
# Ensure definite_bg is strictly 0
raw_fg[definite_bg] = 0

# Keep only the largest connected component (the person)
num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(raw_fg)
if num_labels > 1:
    largest_label = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    raw_fg = np.where(labels == largest_label, 255, 0).astype(np.uint8)

# Fill only small internal pinholes in the person's suit/shirt (area < 500 px),
# but NEVER fill external or arm gap background!
inv_fg = (255 - raw_fg).astype(np.uint8)
num_inv, labels_inv, stats_inv, _ = cv2.connectedComponentsWithStats(inv_fg)
# If an inverse component is small (< 500 px) and doesn't touch the borders, fill it
for i in range(1, num_inv):
    if stats_inv[i, cv2.CC_STAT_AREA] < 800:
        # Check if it's green background - if green, do NOT fill!
        component_pixels = labels_inv == i
        if not np.any(is_green_bg[component_pixels]):
            raw_fg[component_pixels] = 255

# Apply edge smoothing (anti-aliasing)
# A gentle Gaussian blur on the mask gives natural subpixel edge blending
smoothed_alpha = cv2.GaussianBlur(raw_fg.astype(float), (5, 5), 1.2)
smoothed_alpha = np.clip(smoothed_alpha, 0, 255).astype(np.uint8)

# Chroma despill: along the boundary, if any residual green spill remains on hair/jacket,
# desaturate the green component so edges appear clean and neutral
im_clean = im1.copy().astype(float)
edge_zone = (smoothed_alpha > 0) & (smoothed_alpha < 254)
excess_green = im_clean[:, :, 1] - 0.5 * (im_clean[:, :, 0] + im_clean[:, :, 2])
green_fringe = edge_zone & (excess_green > 0)
im_clean[green_fringe, 1] = 0.5 * (im_clean[green_fringe, 0] + im_clean[green_fringe, 2])

# Also check dark hair edge: if hair edge has any bright green/sky tint, blend to dark
hair_zone = (np.arange(h)[:, None] < 300) & edge_zone
hair_excess = (im_clean[:, :, 1] > 70) & hair_zone
im_clean[hair_excess] = im_clean[hair_excess] * 0.7

im_final = np.clip(im_clean, 0, 255).astype(np.uint8)

# Merge into transparent PNG (RGBA)
b, g, r = cv2.split(im_final)
rgba = cv2.merge([b, g, r, smoothed_alpha])

out_path = 'public/media/profile_cutout_clean.png'
cv2.imwrite(out_path, rgba)
print(f'Successfully created clean cutout at {out_path}!')
