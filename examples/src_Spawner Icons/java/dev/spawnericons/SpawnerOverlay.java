package dev.spawnericons;

import net.minecraft.client.gl.RenderPipelines;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.item.ItemStack;
import net.minecraft.item.Items;
import net.minecraft.util.Identifier;

public final class SpawnerOverlay {
   private static final int ICON_SIZE = 16;
   private static final Identifier UNKNOWN = Identifier.of("spawnericons", "textures/gui/unknown.png");

   private SpawnerOverlay() {
   }

   public static void render(DrawContext graphics, ItemStack stack, int x, int y) {
      if (!stack.isEmpty() && stack.isOf(Items.SPAWNER)) {
         Identifier texture = textureFor(SpawnerContents.read(stack));
         if (texture != null) {
            graphics.drawTexture(RenderPipelines.GUI_TEXTURED, texture, x, y, 0.0F, 0.0F, 16, 16, 16, 16);
         }
      }
   }

   private static Identifier textureFor(SpawnerContents.Result result) {
      return switch (result.kind()) {
         case EMPTY -> UNKNOWN;
         case MALFORMED -> null;
         case ENTITY -> {
            String icon = IconCatalog.iconFor(result.entity().getNamespace(), result.entity().getPath());
            yield icon == null ? null : Identifier.of("spawnericons", icon);
         }
      };
   }
}
