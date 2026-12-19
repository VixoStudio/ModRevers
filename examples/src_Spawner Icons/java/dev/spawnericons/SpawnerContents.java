package dev.spawnericons;

import net.minecraft.block.entity.BlockEntityType;
import net.minecraft.component.DataComponentTypes;
import net.minecraft.entity.TypedEntityData;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.nbt.NbtList;
import net.minecraft.util.Identifier;

public final class SpawnerContents {
   private static final int MAX_POTENTIALS_SCANNED = 32;

   private SpawnerContents() {
   }

   public static SpawnerContents.Result read(ItemStack stack) {
      TypedEntityData<BlockEntityType<?>> data = (TypedEntityData<BlockEntityType<?>>)stack.get(DataComponentTypes.BLOCK_ENTITY_DATA);
      if (data == null) {
         return SpawnerContents.Result.EMPTY;
      }

      NbtCompound root = data.copyNbtWithoutId();
      String id = entityId(root.getCompoundOrEmpty("SpawnData"));
      if (id.isEmpty()) {
         NbtList potentials = root.getListOrEmpty("SpawnPotentials");
         int limit = Math.min(potentials.size(), 32);

         for (int i = 0; i < limit && id.isEmpty(); i++) {
            id = entityId(potentials.getCompoundOrEmpty(i).getCompoundOrEmpty("data"));
         }
      }

      return classify(id);
   }

   private static String entityId(NbtCompound spawnData) {
      return spawnData.getCompoundOrEmpty("entity").getString("id", "");
   }

   private static SpawnerContents.Result classify(String id) {
      if (id.isEmpty()) {
         return SpawnerContents.Result.EMPTY;
      }

      Identifier parsed = Identifier.tryParse(id);
      return parsed == null ? SpawnerContents.Result.MALFORMED : new SpawnerContents.Result(SpawnerContents.Kind.ENTITY, parsed);
   }

   public enum Kind {
      EMPTY,
      ENTITY,
      MALFORMED;
   }

   public record Result(SpawnerContents.Kind kind, Identifier entity) {
      static final SpawnerContents.Result EMPTY = new SpawnerContents.Result(SpawnerContents.Kind.EMPTY, null);
      static final SpawnerContents.Result MALFORMED = new SpawnerContents.Result(SpawnerContents.Kind.MALFORMED, null);
   }
}
