import { Eye, Flower2, Hand, Heart, Laugh, MapPinPlus, type LucideIcon } from 'lucide-vue-next'

export const reactionIcon: Record<string, LucideIcon> = {
  seen: Eye,
  like: Heart,
  laugh: Laugh,
  pat: Hand,
  sticker: Flower2,
  together: MapPinPlus,
}
